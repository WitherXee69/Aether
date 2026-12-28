from __future__ import annotations

import math

from PySide6.QtCore import (
    QEasingCurve,
    QElapsedTimer,
    QPointF,
    QRectF,
    Qt,
    QTimer,
    QVariantAnimation,
)
from PySide6.QtGui import (
    QColor,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QWidget

from ui.icons import paint_icon
from ui.motion import dur, motion
from ui.painting import clamp, draw_aether_mark, qc
from ui.styles.theme import display_font, font


CHECKLIST_WIDTH = 512

BOOT_STEP_STATES: tuple[str, ...] = ("pending", "checking", "ready", "warning", "offline", "error")
STANDARD_BOOT_STEPS: tuple[tuple[str, str, str], ...] = (
    ("memory", "Memory modules", "Scanning memory modules\u2026"),
    ("history", "Conversation history", "Looking for conversation history\u2026"),
    ("personality", "Personality modules", "Loading personality modules\u2026"),
)


class _SigilIgnition(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(126, 122)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._progress = 0.0
        self._t = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(900)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.valueChanged.connect(self._on_progress)
        self._elapsed = QElapsedTimer()
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        motion.enabledChanged.connect(self._on_motion_changed)

    def _on_progress(self, value) -> None:
        self._progress = float(value)
        self.update()

    def _tick(self) -> None:
        dt = clamp(self._elapsed.restart() / 1000.0, 0.0, 0.08)
        if dt <= 0.0:
            return
        self._t += dt
        self.update()

    def _start(self) -> None:
        if not motion.enabled:
            self._anim.stop()
            self._progress = 1.0
            self.update()
            return
        self._elapsed.restart()
        self._timer.start()
        if self._progress < 0.999:
            self._anim.stop()
            self._anim.setDuration(dur(900))
            self._anim.setStartValue(self._progress)
            self._anim.setEndValue(1.0)
            self._anim.start()

    def _on_motion_changed(self, enabled: bool) -> None:
        if enabled:
            if self.isVisible():
                self._start()
        else:
            self._anim.stop()
            self._timer.stop()
            self._progress = 1.0
            self.update()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._start()

    def hideEvent(self, event) -> None:  # noqa: N802
        self._timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        cx, cy = w * 0.5, h * 0.5 - 1.0
        s = min(w, h)
        progress = clamp(self._progress)
        t = self._t if motion.enabled else 0.0

        pulse = 0.5 + 0.5 * math.sin(t * 2.1)
        halo_r = s * (0.50 + 0.05 * pulse) * (0.72 + 0.28 * progress)
        halo = QRadialGradient(QPointF(cx, cy - 2.0), halo_r)
        halo.setColorAt(0.0, QColor(255, 111, 174, int((74 + 30 * pulse) * progress)))
        halo.setColorAt(0.48, QColor(150, 120, 255, int(34 * progress)))
        halo.setColorAt(1.0, QColor(95, 231, 224, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QPointF(cx, cy), halo_r, halo_r)

        ring_r = s * 0.455
        ring = QRectF(cx - ring_r, cy - ring_r, ring_r * 2.0, ring_r * 2.0)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(qc("#FF7FBC", 0.18 * progress), 1.2))
        p.drawEllipse(ring)
        if progress > 0.02:
            spin = -90.0 + (t * 82.0 if motion.enabled else 0.0) + 300.0 * (1.0 - progress)
            p.setPen(
                QPen(
                    qc("#A9F5F0", 0.82 * progress),
                    2.0,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                )
            )
            p.drawArc(ring, int(spin * 16), int(-118 * 16))
            bead_angle = math.radians(spin - 118.0)
            bead = QPointF(cx + math.cos(bead_angle) * ring_r, cy + math.sin(bead_angle) * ring_r)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(232, 255, 253, int(238 * progress)))
            p.drawEllipse(bead, 2.6, 2.6)

        mark = s * 0.60
        draw_aether_mark(
            p,
            QRectF(cx - mark / 2.0, cy - mark / 2.0, mark, mark),
            glow=True,
            glow_strength=0.35 + 0.65 * progress,
        )

        if progress < 0.999:
            sx = cx - mark * 0.46
            sweep = QRectF(sx, cy - 1.0, mark * 0.92, 3.0)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qc("#FFF1F8", 0.55 * (1.0 - progress)))
            p.drawRoundedRect(sweep, 1.5, 1.5)
        p.end()


class _SplashWordmark(QWidget):
    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._text = text
        self._pixel = 25.0
        self._font = display_font(self._pixel, 700, spacing=7.0)
        fm = QFontMetricsF(self._font)
        while self._pixel > 14.0 and fm.horizontalAdvance(text) > 452.0:
            self._pixel -= 1.0
            self._font = display_font(self._pixel, 700, spacing=max(2.6, 7.0 * self._pixel / 25.0))
            fm = QFontMetricsF(self._font)
        width = int(fm.horizontalAdvance(text) + 28)
        self.setFixedSize(width, int(self._pixel * 1.45) + 2)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = float(self.width()), float(self.height())
        grad = QLinearGradient(0, 0, w, 0)
        grad.setColorAt(0.0, QColor("#FFFFFF"))
        grad.setColorAt(0.45, QColor("#FFE7F1"))
        grad.setColorAt(0.80, QColor("#FF9CCB"))
        grad.setColorAt(1.0, QColor("#8FF3EC"))
        p.setFont(self._font)
        p.setPen(QPen(grad, 1.0))
        p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, self._text)
        p.end()


class _BootChecklist(QWidget):
    ROW_H = 42.0
    PAD_X = 16.0
    PAD_Y = 12.0

    _TITLE_COLOR = {
        "pending": "#9E84A0",
        "checking": "#FFF1F8",
        "ready": "#FFF1F8",
        "warning": "#FFE7BE",
        "offline": "#C9A9C2",
        "error": "#FFC4D0",
    }
    _DETAIL_COLOR = {
        "pending": "#7E6687",
        "checking": "#A9F5F0",
        "ready": "#8FF7F1",
        "warning": "#FFD27A",
        "offline": "#987E9E",
        "error": "#FF9AB1",
    }
    _DEFAULT_DETAIL = {
        "pending": "Queued",
        "checking": "Checking\u2026",
        "ready": "Ready",
        "warning": "Review",
        "offline": "Offline",
        "error": "Failed",
    }

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedWidth(CHECKLIST_WIDTH)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.steps: dict[str, dict[str, str]] = {}
        self.order: list[str] = []
        for key, label, _default_detail in STANDARD_BOOT_STEPS:
            self._upsert(key, label, "pending", "")
        self._spin = 0.0
        self._elapsed = QElapsedTimer()
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        motion.enabledChanged.connect(self._on_motion_changed)
        self._fit_height()

    def _upsert(self, key: str, label: str, state: str, detail: str) -> None:
        state = state if state in BOOT_STEP_STATES else "warning"
        if key not in self.steps:
            self.order.append(key)
            self.steps[key] = {}
        entry = self.steps[key]
        entry["label"] = label or entry.get("label") or key
        entry["state"] = state
        entry["detail"] = detail or ""

    def _fit_height(self) -> None:
        height = int(self.PAD_Y * 2 + self.ROW_H * max(1, len(self.order)))
        self.setFixedHeight(height)
        self.updateGeometry()

    def set_step(self, key: str, label: str, state: str, detail: str) -> None:
        self._upsert(key, label, state, detail)
        self._fit_height()
        self._sync_timer()
        self.update()

    def _has_checking(self) -> bool:
        return any(entry.get("state") == "checking" for entry in self.steps.values())

    def _sync_timer(self) -> None:
        should_run = self.isVisible() and motion.enabled and self._has_checking()
        if should_run and not self._timer.isActive():
            self._elapsed.restart()
            self._timer.start()
        elif not should_run and self._timer.isActive():
            self._timer.stop()

    def _tick(self) -> None:
        dt = clamp(self._elapsed.restart() / 1000.0, 0.0, 0.08)
        self._spin += dt
        self.update()

    def _on_motion_changed(self, enabled: bool) -> None:
        if enabled:
            self._sync_timer()
        else:
            self._timer.stop()
            self._spin = 0.0
        self.update()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event) -> None:  # noqa: N802
        self._timer.stop()
        super().hideEvent(event)

    def progress(self) -> float:
        if not self.order:
            return 0.0
        done = sum(1 for key in self.order if self.steps[key].get("state") not in ("pending", "checking"))
        return done / float(len(self.order))

    def resolve_pending(self, *, ok: bool) -> None:
        for key in self.order:
            entry = self.steps[key]
            if entry.get("state") in ("pending", "checking"):
                entry["state"] = "warning" if ok else "offline"
                entry["detail"] = "Not reported by backend"
        self._sync_timer()
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = float(self.width()), float(self.height())
        panel = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        fill = QLinearGradient(0.0, 0.0, 0.0, h)
        fill.setColorAt(0.0, QColor(42, 20, 56, 208))
        fill.setColorAt(1.0, QColor(25, 11, 37, 214))
        p.setPen(QPen(QColor(255, 156, 206, 58), 1.0))
        p.setBrush(fill)
        p.drawRoundedRect(panel, 16.0, 16.0)

        title_font = font(13.2, 600)
        detail_font = font(11.6, 500)
        for index, key in enumerate(self.order):
            entry = self.steps[key]
            state = entry.get("state", "pending")
            label = entry.get("label", key)
            detail = entry.get("detail") or self._DEFAULT_DETAIL.get(state, "")
            top = self.PAD_Y + index * self.ROW_H
            cy = top + self.ROW_H / 2.0
            icon_c = QPointF(self.PAD_X + 11.0, cy)

            if index > 0:
                p.setPen(QPen(QColor(255, 170, 214, 16), 1.0))
                p.drawLine(QPointF(self.PAD_X, top), QPointF(w - self.PAD_X, top))

            self._paint_status(p, icon_c, state)

            tx = self.PAD_X + 34.0
            right = w - self.PAD_X
            title_w = 188.0
            p.setFont(title_font)
            p.setPen(QColor(self._TITLE_COLOR.get(state, "#FFF1F8")))
            title = QFontMetricsF(title_font).elidedText(label, Qt.TextElideMode.ElideRight, title_w)
            p.drawText(
                QRectF(tx, top, title_w, self.ROW_H),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                title,
            )

            detail_x = tx + title_w + 10.0
            detail_w = max(40.0, right - detail_x)
            p.setFont(detail_font)
            p.setPen(QColor(self._DETAIL_COLOR.get(state, "#987E9E")))
            detail_text = QFontMetricsF(detail_font).elidedText(detail, Qt.TextElideMode.ElideRight, detail_w)
            p.drawText(
                QRectF(detail_x, top, detail_w, self.ROW_H),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                detail_text,
            )
        p.end()

    def _paint_status(self, p: QPainter, c: QPointF, state: str) -> None:
        if state == "checking":
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(140, 100, 156, 110), 1.6))
            p.drawEllipse(c, 8.0, 8.0)
            angle = -90.0 + (self._spin * 290.0 if motion.enabled else 40.0)
            p.setPen(QPen(QColor("#A9F5F0"), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(QRectF(c.x() - 8.0, c.y() - 8.0, 16.0, 16.0), int(angle * 16), int(-118 * 16))
            return
        if state == "pending":
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(126, 102, 135, 150), 1.4))
            p.drawEllipse(c, 7.0, 7.0)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(126, 102, 135, 120))
            p.drawEllipse(c, 1.6, 1.6)
            return
        palettes = {
            "ready": ("#6FE8B9", "check", "#8FF7F1"),
            "warning": ("#FFD27A", "info", "#FFD27A"),
            "offline": ("#A082A0", "minus", "#D4B6CE"),
            "error": ("#FF5F80", "x", "#FF8CA3"),
        }
        tint, icon, fg = palettes.get(state, palettes["offline"])
        color = QColor(tint)
        fill = QColor(color.red(), color.green(), color.blue(), 38)
        p.setPen(QPen(QColor(color.red(), color.green(), color.blue(), 120), 1.0))
        p.setBrush(fill)
        p.drawEllipse(c, 8.5, 8.5)
        paint_icon(p, icon, QRectF(c.x() - 5.2, c.y() - 5.2, 10.4, 10.4), QColor(fg), 2.0)


class _BootProgress(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedWidth(CHECKLIST_WIDTH)
        self.setFixedHeight(4)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._value = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(220)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_value)

    def _on_value(self, value) -> None:
        self._value = float(value)
        self.update()

    def value(self) -> float:
        return self._value

    def set_value(self, value: float) -> None:
        target = clamp(value)
        self._anim.stop()
        ms = dur(220)
        if ms == 0:
            self._value = target
            self.update()
            return
        self._anim.setDuration(ms)
        self._anim.setStartValue(self._value)
        self._anim.setEndValue(target)
        self._anim.start()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 18))
        p.drawRoundedRect(QRectF(0, 0, w, h), h / 2.0, h / 2.0)
        if self._value > 0.001:
            fill_w = max(h, w * self._value)
            grad = QLinearGradient(0, 0, fill_w, 0)
            grad.setColorAt(0.0, QColor("#FF7FBC"))
            grad.setColorAt(0.55, QColor("#B884FF"))
            grad.setColorAt(1.0, QColor("#5FE7E0"))
            p.setBrush(grad)
            p.drawRoundedRect(QRectF(0, 0, fill_w, h), h / 2.0, h / 2.0)
        p.end()
