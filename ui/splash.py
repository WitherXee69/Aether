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
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFontMetricsF,
    QGuiApplication,
    QLinearGradient,
    QPainter,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ui.components.common import make_label
from ui.greeting import names_from_profile
from ui.components.notifications import NotificationCenter
from ui.components.window_shell import WindowShell
from ui.icons import paint_icon
from ui.motion import dur, motion
from ui.painting import clamp, clear_translucent, draw_aether_mark, qc
from ui.styles import colors
from ui.styles.theme import display_font, font
from version import __version__

WINDOW_MARGIN = 12
SHELL_RADIUS = 22.0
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


class SplashScreen(QWidget):
    finished = Signal()

    WIDTH = 620
    HEIGHT = 500
    BOOT_TIMEOUT_MS = 15000

    def __init__(
        self,
        controller,
        profile: dict | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.controller = controller
        self.profile = dict(profile) if isinstance(profile, dict) else {}
        companion_name, _user_name = names_from_profile(self.profile)
        self._finish_emitted = False
        self._boot_done = False
        self._placed = False
        self.boot_ok = False
        self.boot_summary = ""

        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(self.WIDTH, self.HEIGHT)
        self.setWindowTitle(f"{companion_name} \u2014 starting")

        root = QVBoxLayout(self)
        root.setContentsMargins(WINDOW_MARGIN, WINDOW_MARGIN, WINDOW_MARGIN, WINDOW_MARGIN)
        root.setSpacing(0)
        self.shell = WindowShell(self, radius=SHELL_RADIUS)
        root.addWidget(self.shell)

        content = QVBoxLayout(self.shell)
        content.setContentsMargins(40, 26, 40, 22)
        content.setSpacing(0)

        self.ignition = _SigilIgnition()
        content.addWidget(self.ignition, 0, Qt.AlignmentFlag.AlignHCenter)
        content.addSpacing(2)

        self.wordmark = _SplashWordmark(companion_name.upper())
        content.addWidget(self.wordmark, 0, Qt.AlignmentFlag.AlignHCenter)
        content.addSpacing(4)

        self.tagline = make_label(
            "COMPANION BOOT SEQUENCE",
            font(9.4, 700, spacing=2.2),
            colors.CYBER_SOFT,
        )
        self.tagline.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        content.addWidget(self.tagline)
        content.addSpacing(14)

        self.checklist = _BootChecklist()
        self._base_checklist_height = self.checklist.height()
        content.addWidget(self.checklist, 0, Qt.AlignmentFlag.AlignHCenter)
        content.addSpacing(12)

        self.status_label = make_label(
            "Preparing startup checks\u2026",
            font(12.4, 500),
            colors.TEXT_SECONDARY,
        )
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.status_label.setFixedHeight(20)
        content.addWidget(self.status_label)
        content.addSpacing(8)

        self.progress = _BootProgress()
        content.addWidget(self.progress, 0, Qt.AlignmentFlag.AlignHCenter)
        content.addSpacing(12)

        footer = QHBoxLayout()
        footer.setContentsMargins(2, 0, 2, 0)
        footer.setSpacing(8)
        self.version_label = make_label(
            f"v{__version__}  \u00b7  PREVIEW BUILD",
            font(9.2, 600, spacing=1.1),
            qc(colors.TEXT_MUTED, 0.86),
        )
        footer.addWidget(self.version_label)
        footer.addStretch(1)
        self.backend_label = make_label(
            "",
            font(9.2, 600, spacing=1.1),
            qc(colors.TEXT_MUTED, 0.86),
        )
        footer.addWidget(self.backend_label)
        self._update_backend_label()
        content.addLayout(footer)

        self._watchdog = QTimer(self)
        self._watchdog.setSingleShot(True)
        self._watchdog.timeout.connect(self._on_timeout)
        self._linger = QTimer(self)
        self._linger.setSingleShot(True)
        self._linger.timeout.connect(self._complete)

        self.notifications = NotificationCenter(self.shell)
        self.controller.bootStarted.connect(self._on_boot_started)
        self.controller.bootStep.connect(self._on_boot_step)
        self.controller.bootFinished.connect(self._on_boot_finished)
        self.controller.notification.connect(self.notifications.notify)

    def _safe_is_connected(self) -> bool:
        try:
            return bool(self.controller.is_connected())
        except Exception:  # noqa: BLE001
            return False

    def _update_backend_label(self) -> None:
        label = "Backend attached" if self._safe_is_connected() else "Preview backend"
        self.backend_label.setText(label.upper())

    def begin(self) -> None:
        self._watchdog.start(self.BOOT_TIMEOUT_MS)
        self.status_label.setText("Starting startup checks\u2026")
        QTimer.singleShot(60, self._invoke_start_boot)

    def _invoke_start_boot(self) -> None:
        if self._boot_done or self._finish_emitted:
            return
        try:
            self.controller.start_boot()
        except Exception as exc:  # noqa: BLE001
            self._on_boot_finished(False, f"Backend failed to start \u00b7 {exc}")

    def _on_boot_started(self) -> None:
        if self._boot_done:
            return
        self.status_label.setText("Checking memory, history and personality modules\u2026")

    def _fit_extra_rows(self) -> None:
        extra = max(0, self.checklist.height() - self._base_checklist_height)
        target = self.HEIGHT + extra
        if target == self.height():
            return
        center = self.frameGeometry().center()
        self.setFixedSize(self.WIDTH, target)
        if self._placed and self.isVisible():
            self.move(center.x() - self.width() // 2, center.y() - target // 2)

    def _on_boot_step(self, key: str, label: str, state: str, detail: str) -> None:
        if self._boot_done:
            return
        self.checklist.set_step(key, label, state, detail)
        self._fit_extra_rows()
        self.progress.set_value(self.checklist.progress())
        if state == "checking":
            self.status_label.setText(detail or f"Checking {label.lower()}\u2026")
        elif state in ("error", "warning") and detail:
            self.status_label.setText(f"{label} \u00b7 {detail}")

    def _on_boot_finished(self, ok: bool, summary: str) -> None:
        if self._boot_done:
            return
        self._boot_done = True
        self._watchdog.stop()
        self.boot_ok = bool(ok)
        self.boot_summary = summary or ("Startup complete" if ok else "Started with warnings")
        self.checklist.resolve_pending(ok=self.boot_ok)
        self.progress.set_value(1.0)
        self.status_label.setText(self.boot_summary)
        self._update_backend_label()
        self._linger.start(700 if motion.enabled else 250)

    def _on_timeout(self) -> None:
        if self._boot_done or self._finish_emitted:
            return
        self._on_boot_finished(False, "Startup checks timed out \u00b7 continuing in preview")
        self._linger.start(250 if motion.enabled else 100)

    def _complete(self) -> None:
        if self._finish_emitted:
            return
        self._finish_emitted = True
        self._watchdog.stop()
        self.finished.emit()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if not self._placed:
            self._placed = True
            screen = QGuiApplication.primaryScreen()
            if screen is not None:
                geo = screen.availableGeometry()
                self.move(geo.center() - self.rect().center())

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        clear_translucent(p, QRectF(self.rect()))
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        margin = WINDOW_MARGIN
        rect = QRectF(margin, margin, self.width() - 2 * margin, self.height() - 2 * margin)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for spread, alpha in ((18.0, 6), (11.0, 11), (5.0, 20)):
            p.setPen(QPen(QColor(255, 111, 174, alpha), spread))
            p.drawRoundedRect(rect, SHELL_RADIUS, SHELL_RADIUS)
        p.end()
