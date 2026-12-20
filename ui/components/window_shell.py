"""Root painted surface: rounded dark shell with a glowing sci-fi frame."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import QWidget


class WindowShell(QWidget):
    """Paints the window backdrop and neon frame, cached per size."""

    def __init__(self, parent: QWidget | None = None, radius: float = 18.0) -> None:
        super().__init__(parent)
        self._radius = radius
        self._cache: QPixmap | None = None
        self._cache_key: tuple[int, int, float, float] | None = None

    def set_radius(self, radius: float) -> None:
        if radius != self._radius:
            self._radius = radius
            self._cache = None
            self.update()

    def resizeEvent(self, event) -> None:  # noqa: N802
        self._cache = None
        super().resizeEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        w, h = self.width(), self.height()
        if w < 4 or h < 4:
            return
        dpr = float(self.devicePixelRatioF())
        key = (w, h, dpr, self._radius)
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
        r = self._radius
        inset = 0.8
        rect = QRectF(inset, inset, W - 2 * inset, H - 2 * inset)
        path = QPainterPath()
        path.addRoundedRect(rect, r, r)

        # --- base gradient
        bg = QLinearGradient(0, 0, 0, H)
        bg.setColorAt(0.0, QColor("#0B1424"))
        bg.setColorAt(0.45, QColor("#0A101C"))
        bg.setColorAt(1.0, QColor("#070B14"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bg)
        p.drawPath(path)

        p.save()
        p.setClipPath(path)

        # --- ambient glows
        glow = QRadialGradient(QPointF(W * 0.5, H * 0.30), W * 0.46)
        glow.setColorAt(0.0, QColor(0, 150, 255, 34))
        glow.setColorAt(0.45, QColor(20, 90, 220, 18))
        glow.setColorAt(1.0, QColor(20, 60, 180, 0))
        p.setBrush(glow)
        p.drawRect(QRectF(0, 0, W, H))

        violet = QRadialGradient(QPointF(W * 0.72, H * 0.62), W * 0.30)
        violet.setColorAt(0.0, QColor(96, 70, 220, 18))
        violet.setColorAt(1.0, QColor(96, 70, 220, 0))
        p.setBrush(violet)
        p.drawRect(QRectF(0, 0, W, H))

        # subtle diagonal sheen across the top
        sheen = QLinearGradient(W * 0.26, 0, W * 0.75, H * 0.3)
        sheen.setColorAt(0.0, QColor(90, 170, 255, 0))
        sheen.setColorAt(0.45, QColor(90, 170, 255, 9))
        sheen.setColorAt(0.55, QColor(90, 170, 255, 0))
        p.setBrush(sheen)
        p.drawRect(QRectF(0, 0, W, H * 0.5))

        # bottom vignette
        vig = QLinearGradient(0, H * 0.72, 0, H)
        vig.setColorAt(0.0, QColor(3, 6, 12, 0))
        vig.setColorAt(1.0, QColor(3, 6, 12, 110))
        p.setBrush(vig)
        p.drawRect(QRectF(0, H * 0.7, W, H * 0.3))

        # --- outer soft glow line
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(40, 150, 235, 22), 5.0))
        p.drawPath(path)

        # --- frame border
        border = QLinearGradient(0, 0, W, H)
        border.setColorAt(0.0, QColor("#2E6E9E"))
        border.setColorAt(0.3, QColor("#1C3A59"))
        border.setColorAt(0.65, QColor("#17304A"))
        border.setColorAt(1.0, QColor("#2A6E9E"))
        p.setPen(QPen(border, 1.3))
        p.drawPath(path)

        # --- top edge sheen
        top = QLinearGradient(W * 0.18, 0, W * 0.9, 0)
        top.setColorAt(0.0, QColor(110, 210, 255, 0))
        top.setColorAt(0.25, QColor(110, 210, 255, 110))
        top.setColorAt(0.7, QColor(110, 210, 255, 28))
        top.setColorAt(1.0, QColor(110, 210, 255, 0))
        p.setPen(QPen(top, 1.4))
        p.drawLine(QPointF(W * 0.18, inset + 0.6), QPointF(W * 0.9, inset + 0.6))

        # --- neon corner accents
        rr = max(r, 0.01)

        # top-right: bright blue corner
        tr = QPainterPath()
        tr.moveTo(W - inset - 96, inset + 0.6)
        tr.lineTo(W - inset - rr, inset + 0.6)
        if r > 0:
            tr.arcTo(QRectF(W - inset - 2 * rr, inset, 2 * rr, 2 * rr), 90, -90)
        tr.lineTo(W - inset - 0.6, inset + rr + 46)
        tr_grad = QLinearGradient(W - 140, 0, W, 70)
        tr_grad.setColorAt(0.0, QColor(70, 170, 255, 0))
        tr_grad.setColorAt(0.45, QColor(90, 205, 255, 190))
        tr_grad.setColorAt(1.0, QColor(120, 232, 255, 240))
        p.setPen(QPen(QColor(60, 170, 255, 36), 6.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(tr)
        p.setPen(QPen(tr_grad, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(tr)

        # bottom-left accent (mostly subtle)
        bl = QPainterPath()
        bl.moveTo(inset + 50, H - inset - 0.6)
        bl.lineTo(inset + rr, H - inset - 0.6)
        if r > 0:
            bl.arcTo(QRectF(inset, H - inset - 2 * rr, 2 * rr, 2 * rr), 270, -90)
        bl.lineTo(inset + 0.6, H - inset - rr - 30)
        bl_grad = QLinearGradient(inset, H - 80, inset + 90, H)
        bl_grad.setColorAt(0.0, QColor(60, 170, 255, 0))
        bl_grad.setColorAt(1.0, QColor(80, 190, 255, 170))
        p.setPen(QPen(bl_grad, 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(bl)

        # bottom-right: the signature bright cyan wedge
        br = QPainterPath()
        br.moveTo(W - inset - 150, H - inset - 0.6)
        br.lineTo(W - inset - rr, H - inset - 0.6)
        if r > 0:
            br.arcTo(QRectF(W - inset - 2 * rr, H - inset - 2 * rr, 2 * rr, 2 * rr), 270, 90)
        br.lineTo(W - inset - 0.6, H - inset - rr - 118)
        br_grad = QLinearGradient(W - 190, H, W, H - 150)
        br_grad.setColorAt(0.0, QColor(50, 170, 255, 0))
        br_grad.setColorAt(0.4, QColor(64, 196, 255, 200))
        br_grad.setColorAt(0.72, QColor(110, 235, 255, 255))
        br_grad.setColorAt(1.0, QColor(160, 245, 255, 255))
        p.setPen(QPen(QColor(40, 170, 255, 46), 8.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(br)
        p.setPen(QPen(QColor(40, 190, 255, 72), 4.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(br)
        p.setPen(QPen(br_grad, 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(br)

        # inner echo of the wedge
        echo = QPainterPath()
        echo.moveTo(W - inset - 70, H - inset - 8.5)
        echo.lineTo(W - inset - 8.5, H - inset - 70)
        echo_grad = QLinearGradient(W - 70, H, W, H - 70)
        echo_grad.setColorAt(0.0, QColor(60, 190, 255, 0))
        echo_grad.setColorAt(1.0, QColor(120, 232, 255, 190))
        p.setPen(QPen(echo_grad, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawPath(echo)

        p.restore()
        p.end()
        return pm
