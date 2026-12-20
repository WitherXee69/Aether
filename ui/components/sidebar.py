"""Left navigation sidebar: brand, navigation, decorative scene, profile."""

from __future__ import annotations

import math
import random
import time

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QHBoxLayout,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ui.icons import IconButton, paint_icon
from ui.motion import dur, motion
from ui.painting import clamp, draw_aether_mark, draw_dot, left_rounded_path, lerp, qc
from ui.styles import colors
from ui.styles.theme import font
from .status_dot import PulseDot

NAV_ITEMS: list[tuple[str, str, str]] = [
    ("chat", "Chat", "chat"),
    ("tools", "Tools", "tools"),
    ("memory", "Memory", "memory"),
    ("permissions", "Permissions", "permissions"),
    ("settings", "Settings", "settings"),
]


# ---------------------------------------------------------------------------
# Brand header
# ---------------------------------------------------------------------------


class BrandHeader(QWidget):
    """Aether mark, wordmark and studio line."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(150)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = float(self.width())

        mark_size = 66.0
        draw_aether_mark(p, QRectF((w - mark_size) / 2.0, 4, mark_size, mark_size), glow=True, glow_strength=1.05)

        # Wordmark with generous tracking.
        word_font = font(21, 700, family=None, spacing=6.5)
        p.setFont(word_font)
        fm = QFontMetricsF(word_font)
        text = "AETHER"
        text_width = fm.horizontalAdvance(text)
        # Compensate for trailing letter spacing so the word stays optically centred.
        x = (w - text_width + 6.5) / 2.0
        baseline = 100.0
        grad = QLinearGradient(x, 0, x + text_width, 0)
        grad.setColorAt(0.0, QColor("#D7E9FF"))
        grad.setColorAt(0.5, QColor("#F2F9FF"))
        grad.setColorAt(1.0, QColor("#BFD6F7"))
        p.setPen(QPen(QBrush(grad), 1.0))
        p.drawText(QPointF(x, baseline), text)

        sub_font = font(11, 400, spacing=0.3)
        p.setFont(sub_font)
        p.setPen(qc(colors.TEXT_SECONDARY, 0.95))
        p.drawText(QRectF(0, 108, w, 18), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter, "By Withering Studios")
        p.end()


# ---------------------------------------------------------------------------
# Navigation button
# ---------------------------------------------------------------------------


class NavButton(QAbstractButton):
    """Sidebar navigation entry with animated hover and active states."""

    def __init__(self, key: str, label: str, icon: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.key = key
        self._label = label
        self._icon = icon
        self._hover = 0.0
        self._active = 0.0
        self._hovered = False
        self.setCheckable(True)
        self.setFixedHeight(48)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(170)
        self._hover_anim.setEasingCurve(QEasingCurve(QEasingCurve.Type.OutCubic))
        self._hover_anim.valueChanged.connect(self._set_hover)

        self._active_anim = QVariantAnimation(self)
        self._active_anim.setDuration(260)
        self._active_anim.setEasingCurve(QEasingCurve(QEasingCurve.Type.OutCubic))
        self._active_anim.valueChanged.connect(self._set_active_value)

    @staticmethod
    def _ease(value: float) -> float:
        return 1.0 - (1.0 - value) ** 3

    def _set_hover(self, value) -> None:
        self._hover = float(value)
        self.update()

    def _set_active_value(self, value) -> None:
        self._active = float(value)
        self.update()

    def _run(self, anim: QVariantAnimation, start: float, end: float, ms: int) -> None:
        anim.stop()
        anim.setDuration(dur(ms))
        anim.setStartValue(start)
        anim.setEndValue(end)
        anim.start()

    def set_active(self, active: bool, *, animate: bool = True) -> None:
        self.setChecked(active)
        end = 1.0 if active else 0.0
        if animate and motion.enabled:
            self._run(self._active_anim, self._active, end, 280)
        else:
            self._active_anim.stop()
            self._active = end
            self.update()

    def enterEvent(self, event: QEvent) -> None:  # noqa: N802
        self._hovered = True
        self._run(self._hover_anim, self._hover, 1.0, 170)

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        self._hovered = False
        self._run(self._hover_anim, self._hover, 0.0, 200)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        hover, active = self._hover, self._active
        rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)

        # Hover wash (slightly weaker while the item is already active).
        hover_alpha = hover * (1.0 - 0.55 * active)
        if hover_alpha > 0.005:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qc("#5AB8FF", 0.075 * hover_alpha))
            p.drawRoundedRect(rect, 12, 12)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(qc("#6FCBFF", 0.22 * hover_alpha), 1.0))
            p.drawRoundedRect(rect, 12, 12)

        # Active glow + illuminated background.
        if active > 0.01:
            glow_rect = rect.adjusted(1.5, 1.5, -1.5, -1.5)
            for spread, alpha in ((4.0, 0.055), (2.4, 0.09)):
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(qc(colors.CYAN, alpha * active), spread, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawRoundedRect(glow_rect, 12, 12)

            fill = QLinearGradient(rect.left(), 0, rect.right(), 0)
            fill.setColorAt(0.0, qc("#00AEEA", 0.26 * active))
            fill.setColorAt(0.45, qc("#0B7CD6", 0.11 * active))
            fill.setColorAt(1.0, qc("#2C6BFF", 0.02 * active))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(fill)
            p.drawRoundedRect(rect, 12, 12)

            border = QLinearGradient(rect.left(), 0, rect.right(), 0)
            border.setColorAt(0.0, qc("#4BE0FF", 0.95 * active))
            border.setColorAt(0.45, qc("#1FB4F5", 0.62 * active))
            border.setColorAt(1.0, qc("#2E7BFF", 0.16 * active))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(border, 1.25))
            p.drawRoundedRect(rect, 12, 12)

            # Left accent bar.
            bar = QRectF(rect.left() - 0.5, 10, 3.2, h - 20)
            bar_grad = QLinearGradient(0, bar.top(), 0, bar.bottom())
            bar_grad.setColorAt(0.0, qc("#9CF2FF", active))
            bar_grad.setColorAt(0.5, qc("#2BD3FF", active))
            bar_grad.setColorAt(1.0, qc("#2B7BFF", active * 0.85))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(bar_grad)
            p.drawRoundedRect(bar, 1.6, 1.6)

        # Icon.
        icon_color = _mix_color(QColor(colors.TEXT_SECONDARY), QColor("#CFE4FF"), hover)
        icon_color = _mix_color(icon_color, QColor("#5FE2FF"), active)
        size = 21.0
        icon_rect = QRectF(20, (h - size) / 2.0, size, size)
        if active > 0.02:
            paint_icon(p, self._icon, icon_rect.adjusted(-1.2, -1.2, 1.2, 1.2), qc("#2BD3FF", 0.22 * active), 4.0)
        paint_icon(p, self._icon, icon_rect, icon_color, 1.85)

        # Label.
        label_font = font(14.5, 600 if active > 0.5 else (500 if hover > 0.3 else 400))
        p.setFont(label_font)
        text_color = _mix_color(QColor("#9DB1D0"), QColor("#DCEBFF"), hover)
        text_color = _mix_color(text_color, QColor("#EAF8FF"), active)
        p.setPen(text_color)
        shift = 2.0 * hover * (1.0 - active)
        p.drawText(QRectF(54 + shift, 0, w - 62, h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self._label)
        p.end()


def _mix_color(a: QColor, b: QColor, t: float) -> QColor:
    t = clamp(t)
    return QColor(
        int(a.red() + (b.red() - a.red()) * t),
        int(a.green() + (b.green() - a.green()) * t),
        int(a.blue() + (b.blue() - a.blue()) * t),
        int(a.alpha() + (b.alpha() - a.alpha()) * t),
    )


# ---------------------------------------------------------------------------
# Decorative crystal citadel scene
# ---------------------------------------------------------------------------


class SidebarArt(QWidget):
    """Painterly night scene of a crystal citadel, rendered once per size."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(96)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._cache: QPixmap | None = None
        self._cache_key: tuple[int, int, float] | None = None

    def resizeEvent(self, event) -> None:  # noqa: N802
        self._cache = None
        super().resizeEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        w, h = self.width(), self.height()
        if w < 8 or h < 8:
            return
        dpr = float(self.devicePixelRatioF())
        key = (w, h, dpr)
        if self._cache is None or self._cache_key != key:
            self._cache = self._render(w, h, dpr)
            self._cache_key = key
        p = QPainter(self)
        p.drawPixmap(0, 0, self._cache)
        p.end()

    def _render(self, w: int, h: int, dpr: float) -> QPixmap:
        pm = QPixmap(int(w * dpr), int(h * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        W, H = float(w), float(h)
        horizon = H * 0.79
        spire_x = 0.56 * W
        rng = random.Random(21)
        unit = W / 202.0

        # --- sky glow behind the citadel
        sky = QRadialGradient(QPointF(spire_x, H * 0.44), H * 0.52)
        sky.setColorAt(0.0, QColor(86, 110, 236, 120))
        sky.setColorAt(0.45, QColor(66, 62, 172, 62))
        sky.setColorAt(1.0, QColor(40, 40, 120, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(sky)
        p.drawEllipse(QPointF(spire_x, H * 0.44), H * 0.52, H * 0.52)

        # --- stars
        for _ in range(30):
            sx = rng.uniform(0.02, 0.98) * W
            sy = rng.uniform(0.02, 0.66) * H
            radius = rng.uniform(0.5, 1.25) * unit
            alpha = rng.randint(40, 150)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(190, 224, 255, alpha))
            p.drawEllipse(QPointF(sx, sy), radius, radius)

        # --- luminous clouds (soft radial blobs, squashed vertically)
        def cloud(cx: float, cy: float, rx: float, ry: float, color: QColor, alpha: float) -> None:
            p.save()
            p.translate(cx, cy)
            p.scale(rx, ry)
            g = QRadialGradient(0.0, 0.0, 1.0)
            c0 = QColor(color)
            c0.setAlphaF(alpha)
            c1 = QColor(color)
            c1.setAlphaF(alpha * 0.45)
            g.setColorAt(0.0, c0)
            g.setColorAt(0.55, c1)
            c2 = QColor(color)
            c2.setAlphaF(0.0)
            g.setColorAt(1.0, c2)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(g)
            p.drawEllipse(QPointF(0.0, 0.0), 1.0, 1.0)
            p.restore()

        cloud(0.10 * W, 0.60 * H, 0.52 * W, 0.17 * H, QColor("#6F5FDB"), 0.62)
        cloud(0.42 * W, 0.69 * H, 0.42 * W, 0.13 * H, QColor("#8B7DF2"), 0.46)
        cloud(0.92 * W, 0.58 * H, 0.36 * W, 0.13 * H, QColor("#6355CF"), 0.55)
        cloud(0.18 * W, 0.49 * H, 0.34 * W, 0.09 * H, QColor("#3E58C2"), 0.42)
        cloud(0.78 * W, 0.72 * H, 0.42 * W, 0.10 * H, QColor("#7F8FF2"), 0.34)
        cloud(0.56 * W, 0.77 * H, 0.62 * W, 0.085 * H, QColor("#7E9BF5"), 0.30)

        # --- crystal light shafts behind the tallest spire
        beam = QLinearGradient(spire_x, H * 0.02, spire_x, horizon)
        beam.setColorAt(0.0, QColor(110, 215, 255, 0))
        beam.setColorAt(0.55, QColor(90, 190, 255, 34))
        beam.setColorAt(1.0, QColor(100, 200, 255, 60))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(beam)
        cone = QPainterPath()
        cone.moveTo(spire_x - 0.7 * unit, H * 0.04)
        cone.lineTo(spire_x + 0.7 * unit, H * 0.04)
        cone.lineTo(spire_x + 9.5 * unit, horizon)
        cone.lineTo(spire_x - 9.5 * unit, horizon)
        cone.closeSubpath()
        p.drawPath(cone)

        # --- citadel spires: (x fraction, top fraction, half width as fraction of W)
        spires = [
            (0.27, 0.60, 0.030),
            (0.83, 0.57, 0.034),
            (0.38, 0.46, 0.026),
            (0.71, 0.40, 0.032),
            (0.47, 0.33, 0.034),
            (0.52, 0.50, 0.026),
            (0.635, 0.47, 0.028),
            (0.56, 0.075, 0.062),
        ]

        def spire(xf: float, topf: float, hwf: float) -> None:
            x = xf * W
            top = topf * H
            hw = hwf * W
            fill = QLinearGradient(x, top, x, horizon)
            fill.setColorAt(0.0, QColor("#22355F"))
            fill.setColorAt(0.45, QColor("#101A34"))
            fill.setColorAt(1.0, QColor("#070B18"))

            # main needle
            needle = QPolygonF(
                [QPointF(x, top), QPointF(x + hw * 0.62, lerp(top, horizon, 0.52)), QPointF(x + hw, horizon), QPointF(x - hw, horizon), QPointF(x - hw * 0.62, lerp(top, horizon, 0.52))]
            )
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(fill)
            p.drawPolygon(needle)

            # stepped skirt
            shoulder_y = lerp(top, horizon, 0.66)
            skirt = QPolygonF(
                [QPointF(x - hw * 1.05, shoulder_y), QPointF(x + hw * 1.05, shoulder_y), QPointF(x + hw * 1.75, horizon), QPointF(x - hw * 1.75, horizon)]
            )
            p.drawPolygon(skirt)

            # rim light on the left flank
            rim = QPainterPath()
            rim.moveTo(x, top)
            rim.lineTo(x - hw * 0.62, lerp(top, horizon, 0.52))
            rim.lineTo(x - hw, horizon)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(90, 205, 255, 40), 3.4 * unit, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.drawPath(rim)
            p.setPen(QPen(QColor(125, 222, 255, 150), 1.0 * unit, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.drawPath(rim)

            # lit windows on the main spire
            if hw > 0.05 * W:
                for frac, wf, alpha in ((0.30, 0.34, 230), (0.41, 0.5, 190), (0.52, 0.66, 220), (0.62, 0.8, 150)):
                    wy = lerp(top, horizon, frac)
                    ww = hw * wf
                    wrect = QRectF(x - ww * 0.5, wy, ww, max(1.6 * unit, H * 0.008))
                    glow = QRadialGradient(QPointF(x, wy + wrect.height() / 2), ww * 1.5)
                    glow.setColorAt(0.0, QColor(80, 220, 255, 120))
                    glow.setColorAt(1.0, QColor(80, 220, 255, 0))
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(glow)
                    p.drawEllipse(QPointF(x, wy + wrect.height() / 2), ww * 1.5, wrect.height() * 3.0)
                    p.setBrush(QColor(175, 238, 255, alpha))
                    p.drawRoundedRect(wrect, 1.0 * unit, 1.0 * unit)
            else:
                # tiny glints on outer towers
                gy = lerp(top, horizon, 0.55)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(150, 228, 255, 170))
                p.drawRoundedRect(QRectF(x - 0.9 * unit, gy, 1.8 * unit, 3.6 * unit), 0.8 * unit, 0.8 * unit)

        for index in range(len(spires) - 1):
            spire(*spires[index])
        # halo behind the main crown
        crown = QRadialGradient(QPointF(spire_x, H * 0.26), H * 0.22)
        crown.setColorAt(0.0, QColor(110, 220, 255, 95))
        crown.setColorAt(1.0, QColor(80, 160, 255, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(crown)
        p.drawEllipse(QPointF(spire_x, H * 0.26), H * 0.22, H * 0.22)
        spire(*spires[-1])

        # sparkles around the towers
        for _ in range(14):
            sx = spire_x + rng.uniform(-0.22, 0.22) * W
            sy = rng.uniform(0.14, 0.6) * H
            c = QColor("#9FE8FF")
            c.setAlpha(rng.randint(90, 200))
            draw_dot(p, QPointF(sx, sy), rng.uniform(0.5, 1.0) * unit, c)

        # --- horizon glow
        hg = QLinearGradient(0, 0, W, 0)
        hg.setColorAt(0.0, QColor(120, 140, 255, 0))
        hg.setColorAt(0.35, QColor(90, 170, 255, 80))
        hg.setColorAt(0.56, QColor(120, 225, 255, 170))
        hg.setColorAt(0.78, QColor(150, 120, 255, 80))
        hg.setColorAt(1.0, QColor(120, 140, 255, 0))
        p.setPen(QPen(hg, 1.4 * unit))
        p.drawLine(QPointF(0, horizon), QPointF(W, horizon))

        # --- water
        water = QLinearGradient(0, horizon, 0, H)
        water.setColorAt(0.0, QColor("#122650"))
        water.setColorAt(0.35, QColor("#0B1734"))
        water.setColorAt(1.0, QColor("#050812"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(water)
        p.drawRect(QRectF(0, horizon, W, H - horizon))

        # reflection column
        refl = QRadialGradient(QPointF(spire_x, horizon + (H - horizon) * 0.25), (H - horizon) * 0.9)
        refl.setColorAt(0.0, QColor(90, 205, 255, 90))
        refl.setColorAt(0.5, QColor(70, 130, 235, 36))
        refl.setColorAt(1.0, QColor(60, 100, 220, 0))
        p.save()
        p.translate(spire_x, horizon)
        p.scale(0.42, 1.0)
        p.translate(-spire_x, -horizon)
        p.setBrush(refl)
        p.drawEllipse(QPointF(spire_x, horizon), (H - horizon) * 0.9, (H - horizon) * 0.9)
        p.restore()

        # shimmering reflection lines
        for i in range(16):
            frac = i / 15.0
            y = horizon + 2.5 * unit + frac * (H - horizon) * 0.86
            width = (10.0 + rng.uniform(-4.0, 6.0) + frac * 8.0) * unit
            cx = spire_x + rng.uniform(-7.0, 7.0) * unit * (0.4 + frac)
            color = _mix_color(QColor("#62D6FF"), QColor("#9B8CFF"), frac * 0.8)
            color.setAlpha(int((150 - 95 * frac) * (0.55 + 0.45 * rng.random())))
            p.setPen(QPen(color, max(1.0, 1.6 * unit - frac * 0.6 * unit), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(cx - width / 2, y), QPointF(cx + width / 2, y))

        # --- foreground banks
        left_bank = QPolygonF(
            [
                QPointF(0, H),
                QPointF(0, horizon + 0.035 * H),
                QPointF(0.10 * W, horizon + 0.005 * H),
                QPointF(0.22 * W, horizon + 0.045 * H),
                QPointF(0.33 * W, horizon + 0.12 * H),
                QPointF(0.42 * W, H),
            ]
        )
        right_bank = QPolygonF(
            [
                QPointF(W, H),
                QPointF(W, horizon + 0.02 * H),
                QPointF(0.88 * W, horizon + 0.0 * H),
                QPointF(0.77 * W, horizon + 0.055 * H),
                QPointF(0.67 * W, horizon + 0.13 * H),
                QPointF(0.6 * W, H),
            ]
        )
        bank_fill = QLinearGradient(0, horizon, 0, H)
        bank_fill.setColorAt(0.0, QColor("#070C1C"))
        bank_fill.setColorAt(1.0, QColor("#03050C"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bank_fill)
        p.drawPolygon(left_bank)
        p.drawPolygon(right_bank)
        # rim highlights on the banks
        p.setBrush(Qt.BrushStyle.NoBrush)
        ridge = QPainterPath()
        ridge.moveTo(0, horizon + 0.035 * H)
        ridge.lineTo(0.10 * W, horizon + 0.005 * H)
        ridge.lineTo(0.22 * W, horizon + 0.045 * H)
        ridge.lineTo(0.33 * W, horizon + 0.12 * H)
        p.setPen(QPen(QColor(80, 150, 235, 70), 1.1 * unit, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(ridge)

        # --- fade edges into the sidebar surface
        top_fade = QLinearGradient(0, 0, 0, H * 0.20)
        top_fade.setColorAt(0.0, QColor(11, 18, 32, 235))
        top_fade.setColorAt(1.0, QColor(11, 18, 32, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(top_fade)
        p.drawRect(QRectF(0, 0, W, H * 0.20))

        bottom_fade = QLinearGradient(0, H * 0.80, 0, H)
        bottom_fade.setColorAt(0.0, QColor(9, 15, 27, 0))
        bottom_fade.setColorAt(1.0, QColor(9, 15, 27, 250))
        p.setBrush(bottom_fade)
        p.drawRect(QRectF(0, H * 0.80, W, H * 0.20))

        p.end()
        return pm


# ---------------------------------------------------------------------------
# Small widgets: avatar, profile card, waveform
# ---------------------------------------------------------------------------


def draw_avatar(p: QPainter, rect: QRectF, glow: bool = True) -> None:
    """Circular profile avatar with a gradient ring and a stylised W."""
    c = rect.center()
    r = min(rect.width(), rect.height()) / 2.0
    if glow:
        halo = QRadialGradient(c, r * 1.55)
        halo.setColorAt(0.0, QColor(150, 110, 255, 90))
        halo.setColorAt(0.6, QColor(60, 130, 255, 40))
        halo.setColorAt(1.0, QColor(60, 130, 255, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(c, r * 1.55, r * 1.55)

    ring = QLinearGradient(rect.left(), rect.top(), rect.right(), rect.bottom())
    ring.setColorAt(0.0, QColor("#47E1FF"))
    ring.setColorAt(0.45, QColor("#4A8CFF"))
    ring.setColorAt(1.0, QColor("#A27BFF"))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(ring, max(2.0, r * 0.11)))
    p.drawEllipse(c, r - 1.2, r - 1.2)

    inner = QRadialGradient(QPointF(c.x() - r * 0.3, c.y() - r * 0.4), r * 1.5)
    inner.setColorAt(0.0, QColor("#2A3B78"))
    inner.setColorAt(0.55, QColor("#151F44"))
    inner.setColorAt(1.0, QColor("#0A1026"))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(inner)
    p.drawEllipse(c, r - max(3.2, r * 0.17), r - max(3.2, r * 0.17))

    # Stylised crown-like W.
    w_path = QPainterPath()
    ww = r * 0.92
    wy = r * 0.50
    w_path.moveTo(c.x() - ww * 0.52, c.y() - wy * 0.42)
    w_path.lineTo(c.x() - ww * 0.22, c.y() + wy * 0.5)
    w_path.lineTo(c.x(), c.y() - wy * 0.02)
    w_path.lineTo(c.x() + ww * 0.22, c.y() + wy * 0.5)
    w_path.lineTo(c.x() + ww * 0.52, c.y() - wy * 0.42)
    grad = QLinearGradient(c.x() - ww * 0.5, 0, c.x() + ww * 0.5, 0)
    grad.setColorAt(0.0, QColor("#7FE9FF"))
    grad.setColorAt(0.5, QColor("#C9C2FF"))
    grad.setColorAt(1.0, QColor("#B28CFF"))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(grad, max(1.8, r * 0.14), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.drawPath(w_path)


class ProfileCard(QAbstractButton):
    """User profile / workspace switcher placeholder."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(66)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setToolTip("Account switcher (placeholder)")
        self._hover = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(170)
        self._anim.valueChanged.connect(self._on_value)

    def _on_value(self, value) -> None:
        self._hover = float(value)
        self.update()

    def _animate(self, target: float) -> None:
        self._anim.stop()
        self._anim.setDuration(dur(180))
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(target)
        self._anim.start()

    def enterEvent(self, event: QEvent) -> None:  # noqa: N802
        self._animate(1.0)

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        self._animate(0.0)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        hover = self._hover
        pressed = self.isDown()

        fill = QLinearGradient(0, 0, 0, h)
        fill.setColorAt(0.0, _mix_color(QColor(18, 30, 50), QColor(24, 44, 72), hover))
        fill.setColorAt(1.0, _mix_color(QColor(13, 23, 40), QColor(17, 33, 58), hover))
        p.setPen(QPen(_mix_color(QColor(34, 58, 91), QColor(64, 160, 230), hover), 1.0))
        p.setBrush(fill)
        p.drawRoundedRect(rect, 14, 14)
        if pressed:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 200, 255, 22))
            p.drawRoundedRect(rect, 14, 14)

        avatar_rect = QRectF(12, (h - 40) / 2, 40, 40)
        draw_avatar(p, avatar_rect, glow=False)

        p.setFont(font(14.5, 600))
        p.setPen(QColor(colors.TEXT_PRIMARY))
        p.drawText(QRectF(62, 13, w - 92, 20), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "WitherXee")
        p.setFont(font(11.5, 400))
        p.setPen(qc(colors.TEXT_SECONDARY, 0.92))
        p.drawText(QRectF(62, 33, w - 92, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "Personal Workspace")

        chevron_color = _mix_color(QColor(colors.TEXT_MUTED), QColor(colors.TEXT_PRIMARY), hover)
        paint_icon(p, "chevron-down", QRectF(w - 30, h / 2 - 7, 14, 14), chevron_color, 2.0)
        p.end()


class Waveform(QWidget):
    """Small heartbeat style activity trace."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(86, 22)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._t = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._step)
        motion.enabledChanged.connect(self._sync_timer)

    def _step(self) -> None:
        self._t += 0.05
        self.update()

    def _sync_timer(self) -> None:
        if motion.enabled and self.isVisible():
            self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event) -> None:  # noqa: N802
        super().hideEvent(event)
        self._timer.stop()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        mid = h / 2.0
        path = QPainterPath()
        steps = 56
        t = self._t
        for i in range(steps + 1):
            u = i / steps
            x = 2 + u * (w - 4)
            # Two travelling pulses across a mostly flat baseline.
            pulse = 0.0
            for offset in (0.0, 0.5):
                phase = (u * 1.1 - t * 0.55 + offset) % 1.0
                if phase < 0.12:
                    pulse += math.exp(-((phase - 0.06) / 0.022) ** 2) * 0.85
                    pulse -= math.exp(-((phase - 0.085) / 0.016) ** 2) * 0.42
            wobble = math.sin(u * 13 + t * 1.8) * 0.10 + math.sin(u * 29 - t * 2.4) * 0.05
            y = mid - (pulse + wobble) * (h * 0.36)
            y = max(2.5, min(h - 2.5, y))
            if i == 0:
                path.moveTo(x, y)
            else:
                path.lineTo(x, y)
        grad = QLinearGradient(0, 0, w, 0)
        grad.setColorAt(0.0, QColor(0, 200, 255, 40))
        grad.setColorAt(0.3, QColor(0, 200, 255, 210))
        grad.setColorAt(1.0, QColor(70, 150, 255, 230))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(0, 200, 255, 38), 4.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(path)
        p.setPen(QPen(grad, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(path)
        p.end()


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------


class Sidebar(QWidget):
    """Fixed width navigation panel."""

    navigationChanged = Signal(str)
    profileClicked = Signal()
    infoClicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedWidth(240)
        self._corner_radius = 18.0
        self._buttons: dict[str, NavButton] = {}
        self._active_key = "chat"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 12)
        layout.setSpacing(0)

        layout.addWidget(BrandHeader())
        layout.addSpacing(14)

        nav = QVBoxLayout()
        nav.setContentsMargins(0, 0, 0, 0)
        nav.setSpacing(7)
        for key, label, icon in NAV_ITEMS:
            button = NavButton(key, label, icon)
            button.clicked.connect(lambda _checked=False, k=key: self._on_nav_clicked(k))
            self._buttons[key] = button
            nav.addWidget(button)
        layout.addLayout(nav)

        layout.addSpacing(6)
        self._art = SidebarArt()
        layout.addWidget(self._art, 1)
        layout.addSpacing(8)

        self.profile = ProfileCard()
        self.profile.clicked.connect(self.profileClicked)
        layout.addWidget(self.profile)
        layout.addSpacing(8)

        status_row = QHBoxLayout()
        status_row.setContentsMargins(6, 0, 4, 0)
        status_row.setSpacing(4)
        status_row.addWidget(PulseDot(colors.GREEN, 16))
        online = _make_label("Online", font(12.5, 600), colors.GREEN)
        status_row.addWidget(online)
        status_row.addStretch(1)
        status_row.addWidget(Waveform())
        layout.addLayout(status_row)
        layout.addSpacing(10)

        divider = QWidget()
        divider.setFixedHeight(1)
        divider.setStyleSheet("background: rgba(52, 82, 122, 0.55);")
        layout.addWidget(divider)
        layout.addSpacing(8)

        footer = QHBoxLayout()
        footer.setContentsMargins(6, 0, 0, 0)
        footer.setSpacing(2)
        version = _make_label("Aether v1.0.0-beta", font(11.5, 400), qc(colors.TEXT_SECONDARY, 0.9))
        footer.addWidget(version)
        footer.addStretch(1)
        info = IconButton("info", 26, 16, colors.TEXT_SECONDARY, "#DCEBFF")
        info.setToolTip("About this preview build")
        info.clicked.connect(self.infoClicked)
        info.setCursor(Qt.CursorShape.PointingHandCursor)
        footer.addWidget(info)
        layout.addLayout(footer)

        self.set_active("chat", animate=False)

    # -------------------------------------------------------------- behaviour

    def _on_nav_clicked(self, key: str) -> None:
        if key == self._active_key:
            self._buttons[key].setChecked(True)
            return
        self.set_active(key, animate=True)
        self.navigationChanged.emit(key)

    def set_active(self, key: str, *, animate: bool = True) -> None:
        if key not in self._buttons:
            return
        self._active_key = key
        for name, button in self._buttons.items():
            button.setChecked(name == key)
            button.set_active(name == key, animate=animate)

    def active_key(self) -> str:
        return self._active_key

    def set_corner_radius(self, radius: float) -> None:
        if radius != self._corner_radius:
            self._corner_radius = radius
            self.update()

    # --------------------------------------------------------------- painting

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        r = self._corner_radius
        path = left_rounded_path(QRectF(0, 0, w, h), r)

        bg = QLinearGradient(0, 0, 0, h)
        bg.setColorAt(0.0, QColor("#0E1829"))
        bg.setColorAt(0.4, QColor("#0B1322"))
        bg.setColorAt(1.0, QColor("#080E19"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bg)
        p.drawPath(path)

        # soft cyan aura near the top-left and a violet breath near the art
        p.save()
        p.setClipPath(path)
        top_aura = QRadialGradient(QPointF(w * 0.25, -h * 0.04), w * 0.95)
        top_aura.setColorAt(0.0, QColor(0, 170, 255, 36))
        top_aura.setColorAt(0.5, QColor(30, 110, 255, 12))
        top_aura.setColorAt(1.0, QColor(30, 110, 255, 0))
        p.setBrush(top_aura)
        p.drawRect(QRectF(0, 0, w, h * 0.5))

        low_aura = QRadialGradient(QPointF(w * 0.55, h * 0.7), w * 0.9)
        low_aura.setColorAt(0.0, QColor(80, 70, 210, 28))
        low_aura.setColorAt(1.0, QColor(60, 60, 200, 0))
        p.setBrush(low_aura)
        p.drawRect(QRectF(0, h * 0.45, w, h * 0.55))

        # fine diagonal sheen across the upper navigation area
        sheen = QLinearGradient(0, 0, w, h * 0.55)
        sheen.setColorAt(0.0, QColor(120, 190, 255, 10))
        sheen.setColorAt(0.5, QColor(120, 190, 255, 0))
        p.setBrush(sheen)
        p.drawRect(QRectF(0, 0, w, h * 0.55))
        p.restore()

        # hairline border with a bright top-left arc
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(40, 68, 104, 190), 1.0))
        p.drawPath(path)

        accent = QPainterPath()
        accent.moveTo(0, r + 44)
        accent.lineTo(0, r)
        accent.arcTo(QRectF(0, 0, 2 * r, 2 * r), 180, -90)
        accent.lineTo(r + 58, 0)
        grad = QLinearGradient(0, 0, r + 58, 0)
        grad.setColorAt(0.0, QColor(60, 220, 255, 230))
        grad.setColorAt(0.5, QColor(60, 200, 255, 120))
        grad.setColorAt(1.0, QColor(60, 200, 255, 0))
        p.setPen(QPen(grad, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawPath(accent)
        # vertical cyan fade on the upper-left edge
        vgrad = QLinearGradient(0, r, 0, r + 96)
        vgrad.setColorAt(0.0, QColor(60, 220, 255, 200))
        vgrad.setColorAt(1.0, QColor(60, 200, 255, 0))
        p.setPen(QPen(vgrad, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(1.0, r + 4), QPointF(1.0, r + 96))

        # right edge highlight
        edge = QLinearGradient(0, 0, 0, h)
        edge.setColorAt(0.0, QColor(70, 160, 235, 0))
        edge.setColorAt(0.18, QColor(70, 170, 240, 80))
        edge.setColorAt(0.6, QColor(50, 100, 170, 36))
        edge.setColorAt(1.0, QColor(50, 100, 170, 0))
        p.setPen(QPen(edge, 1.0))
        p.drawLine(QPointF(w - 0.5, 0), QPointF(w - 0.5, h))
        p.end()


def _make_label(text: str, text_font, color: QColor):
    from PySide6.QtWidgets import QLabel

    label = QLabel(text)
    label.setFont(text_font)
    color = qc(color)
    label.setStyleSheet(
        f"color: rgba({color.red()}, {color.green()}, {color.blue()}, {color.alpha()}); background: transparent;"
    )
    label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
    return label
