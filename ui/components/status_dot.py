"""Pulsing status indicator shared by the top bar and sidebar."""

from __future__ import annotations

import math
import time

from PySide6.QtCore import QPointF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QRadialGradient
from PySide6.QtWidgets import QWidget

from ui.motion import motion


class PulseDot(QWidget):
    """A small glowing dot that breathes gently."""

    def __init__(self, color: str = "#20E3A2", size: int = 16, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._color = QColor(color)
        self._size = size
        self._phase = 0.0
        self.setFixedSize(QSize(size, size))
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._step)
        motion.enabledChanged.connect(self._on_motion_changed)

    def _on_motion_changed(self, enabled: bool) -> None:
        self._sync_timer()
        if not enabled:
            self._phase = 0.35
            self.update()

    def _sync_timer(self) -> None:
        if motion.enabled and self.isVisible():
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event) -> None:  # noqa: N802
        super().hideEvent(event)
        self._timer.stop()

    def _step(self) -> None:
        self._phase = (time.monotonic() * 0.9) % 1.0
        self.update()

    def set_color(self, color: str) -> None:
        self._color = QColor(color)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        c = QPointF(self.width() / 2.0, self.height() / 2.0)
        base_r = max(2.2, self._size * 0.24)
        halo_r = base_r * (1.8 + 1.5 * (0.5 + 0.5 * math.sin(self._phase * math.tau)))
        grad = QRadialGradient(c, halo_r)
        halo = QColor(self._color)
        halo.setAlphaF(0.42)
        grad.setColorAt(0.0, halo)
        mid = QColor(self._color)
        mid.setAlphaF(0.16)
        grad.setColorAt(0.55, mid)
        end = QColor(self._color)
        end.setAlphaF(0.0)
        grad.setColorAt(1.0, end)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(grad)
        p.drawEllipse(c, halo_r, halo_r)
        p.setBrush(self._color)
        p.drawEllipse(c, base_r, base_r)
