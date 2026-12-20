"""Custom slim application bar with status and native window controls."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QLabel, QWidget

from ui.icons import paint_icon
from ui.motion import dur
from ui.painting import draw_aether_mark, qc
from ui.styles import colors
from ui.styles.theme import font
from .status_dot import PulseDot


class WindowButton(QAbstractButton):
    """Minimise / maximise / close button with hover wash."""

    def __init__(self, kind: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._kind = kind  # "min" | "max" | "close"
        self._hover = 0.0
        self._pressed = False
        self.setFixedSize(42, 32)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(140)
        self._anim.valueChanged.connect(self._on_anim)

    def _on_anim(self, value) -> None:
        self._hover = float(value)
        self.update()

    def _animate(self, target: float) -> None:
        self._anim.stop()
        self._anim.setDuration(dur(140))
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(target)
        self._anim.start()

    def enterEvent(self, event: QEvent) -> None:  # noqa: N802
        self._animate(1.0)

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        self._animate(0.0)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._pressed = False
        self.update()
        super().mouseReleaseEvent(event)

    def set_kind(self, kind: str) -> None:
        if kind != self._kind:
            self._kind = kind
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        rect = QRectF(1, 1, w - 2, h - 2)
        hover = self._hover

        if hover > 0.01 or self._pressed:
            if self._kind == "close":
                alpha = (0.95 if self._pressed else 0.86) * hover
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(qc("#E54860", alpha))
                p.drawRoundedRect(rect, 9, 9)
            else:
                p.setPen(QPen(qc("#7FB6FF", 0.14 * hover), 1.0))
                p.setBrush(qc("#7FB6FF", (0.16 if self._pressed else 0.09) * hover))
                p.drawRoundedRect(rect, 9, 9)

        icon_name = "restore" if self._kind == "max" and self._restore_glyph() else ("square" if self._kind == "max" else ("minus" if self._kind == "min" else "x"))
        if self._kind == "close":
            color = qc("#FFFFFF", 0.85 + 0.15 * hover)
        else:
            color = QColor(
                int(154 + (232 - 154) * hover),
                int(174 + (241 - 174) * hover),
                int(205 + (255 - 205) * hover),
            )
        size = 15.0
        paint_icon(p, icon_name, QRectF((w - size) / 2, (h - size) / 2, size, size), color, 1.75)
        p.end()

    def _restore_glyph(self) -> bool:
        parent = self.parentWidget()
        checker = getattr(parent, "is_maximized", None)
        return bool(checker()) if callable(checker) else False


class TopBar(QWidget):
    """Drag region, connection status and window controls."""

    minimizeRequested = Signal()
    maximizeRequested = Signal()
    closeRequested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(56)
        self._maximized = False
        self._drag_offset = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 0, 10, 0)
        layout.setSpacing(0)

        self._mark = _MiniMark()
        layout.addWidget(self._mark, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addSpacing(6)
        layout.addWidget(PulseDot(colors.GREEN, 15), 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addSpacing(5)
        self._status = QLabel("Aether is ready.")
        self._status.setFont(font(13.5, 500))
        self._status.setStyleSheet("color: #D5E4F8; background: transparent;")
        self._status.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(self._status, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addStretch(1)

        self.btn_min = WindowButton("min")
        self.btn_max = WindowButton("max")
        self.btn_close = WindowButton("close")
        self.btn_min.setToolTip("Minimize")
        self.btn_close.setToolTip("Close")
        self.btn_min.clicked.connect(self.minimizeRequested)
        self.btn_max.clicked.connect(self.maximizeRequested)
        self.btn_close.clicked.connect(self.closeRequested)
        for button in (self.btn_min, self.btn_max, self.btn_close):
            layout.addWidget(button, 0, Qt.AlignmentFlag.AlignVCenter)
        self._update_max_tooltip()

    def is_maximized(self) -> bool:
        return self._maximized

    def set_maximized(self, maximized: bool) -> None:
        self._maximized = maximized
        self._update_max_tooltip()
        self.btn_max.update()

    def _update_max_tooltip(self) -> None:
        self.btn_max.setToolTip("Restore down" if self._maximized else "Maximize")

    def set_status(self, text: str) -> None:
        self._status.setText(text)

    # -- dragging ------------------------------------------------------------

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            window = self.window()
            handle = window.windowHandle()
            if handle is not None and handle.startSystemMove():
                event.accept()
                return
            self._drag_offset = event.globalPosition().toPoint() - window.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.window().move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.maximizeRequested.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())

        wash = QLinearGradient(0, 0, w, 0)
        wash.setColorAt(0.0, QColor(0, 180, 255, 16))
        wash.setColorAt(0.35, QColor(0, 150, 255, 5))
        wash.setColorAt(1.0, QColor(0, 150, 255, 0))
        p.fillRect(QRectF(0, 0, w, h), wash)

        line = QLinearGradient(0, 0, w, 0)
        line.setColorAt(0.0, QColor(40, 80, 125, 0))
        line.setColorAt(0.08, QColor(48, 96, 146, 160))
        line.setColorAt(0.6, QColor(44, 86, 132, 120))
        line.setColorAt(1.0, QColor(44, 86, 132, 0))
        p.setPen(QPen(line, 1.0))
        p.drawLine(QPointF(0, h - 0.5), QPointF(w, h - 0.5))
        p.end()


class _MiniMark(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(QSize(28, 28))
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        draw_aether_mark(p, QRectF(1, 1, 26, 26), glow=True, glow_strength=0.7)
        p.end()
