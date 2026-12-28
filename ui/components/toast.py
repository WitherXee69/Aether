from __future__ import annotations

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from ui.icons import paint_icon
from ui.motion import dur
from ui.styles.theme import font


class Toast(QWidget):
    """Transient pill-shaped notice shown above the composer."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setFixedHeight(42)
        self.setFixedWidth(320)
        self._text = ""
        self._opacity = 0.0
        self._anchor: QWidget | None = None
        self.hide()

        self._fade = QVariantAnimation(self)
        self._fade.valueChanged.connect(self._on_fade)
        self._fade.finished.connect(self._on_fade_finished)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fade_out)

    def _on_fade(self, value) -> None:
        self._opacity = float(value)
        self.update()

    def _on_fade_finished(self) -> None:
        if self._opacity <= 0.01:
            self.hide()

    def show_message(self, text: str, anchor: QWidget | None = None) -> None:
        self._anchor = anchor
        max_width = 560
        if anchor is not None:
            max_width = max(240, min(560, anchor.width() - 36))
        text_font = font(13, 500)
        fm = QFontMetricsF(text_font)
        available = max_width - 26 - 18 - 9 - 24
        self._text = fm.elidedText(text, Qt.TextElideMode.ElideRight, available)
        width = int(26 + 18 + 9 + fm.horizontalAdvance(self._text) + 24)
        self.setFixedWidth(max(200, min(max_width, width)))
        self.reposition()
        self.raise_()
        self.show()

        self._timer.stop()
        self._fade.stop()
        ms = dur(180)
        if ms == 0:
            self._opacity = 1.0
            self.update()
        else:
            self._fade.setDuration(ms)
            self._fade.setStartValue(self._opacity)
            self._fade.setEndValue(1.0)
            self._fade.start()
        self._timer.start(3400)

    def _fade_out(self) -> None:
        self._fade.stop()
        ms = dur(260)
        if ms == 0:
            self._opacity = 0.0
            self.update()
            self.hide()
            return
        self._fade.setDuration(ms)
        self._fade.setStartValue(self._opacity)
        self._fade.setEndValue(0.0)
        self._fade.start()

    def reposition(self) -> None:
        parent = self.parentWidget()
        if parent is None or self._anchor is None:
            return
        origin = self._anchor.mapTo(parent, QPoint(0, 0))
        x = origin.x() + (self._anchor.width() - self.width()) // 2
        y = origin.y() + self._anchor.height() - self.height() - 176
        x = max(10, min(parent.width() - self.width() - 10, x))
        y = max(10, min(parent.height() - self.height() - 10, y))
        self.move(x, y)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        p.setOpacity(self._opacity)
        w, h = float(self.width()), float(self.height())
        rect = QRectF(1.0, 1.0, w - 2.0, h - 2.0)
        radius = rect.height() / 2.0

        p.setPen(QPen(QColor(255, 111, 174, 54), 7.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect.adjusted(1.5, 1.5, -1.5, -1.5), radius, radius)

        fill = QColor(32, 14, 44, 246)
        p.setBrush(fill)
        p.setPen(QPen(QColor(255, 172, 214, 126), 1.1))
        p.drawRoundedRect(rect, radius, radius)

        c = QPointF(26.0, h / 2.0)
        halo = QRadialGradient(c, 16)
        halo.setColorAt(0.0, QColor(95, 231, 224, 70))
        halo.setColorAt(1.0, QColor(95, 231, 224, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(c, 16, 16)
        paint_icon(p, "info", QRectF(17, h / 2.0 - 9, 18, 18), QColor("#A9F5F0"), 1.9)

        p.setFont(font(13, 500))
        p.setPen(QColor("#FFF1F8"))
        p.drawText(QRectF(44, 0, w - 44 - 16, h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self._text)
        p.end()
