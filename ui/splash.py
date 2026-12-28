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
from .components.splash_widgets import (
    BOOT_STEP_STATES,
    CHECKLIST_WIDTH,
    STANDARD_BOOT_STEPS,
    _BootChecklist,
    _BootProgress,
    _SigilIgnition,
    _SplashWordmark,
)


WINDOW_MARGIN = 12
SHELL_RADIUS = 22.0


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
