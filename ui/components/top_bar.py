from __future__ import annotations

from PySide6.QtCore import QEvent, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QWidget

from ui.motion import dur
from ui.painting import qc


class WindowButton(QAbstractButton):
    """Minimise / maximise / close button with a quiet hover wash."""

    def __init__(self, kind: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._kind = kind  # "min" | "max" | "close"
        self._hover = 0.0
        self._pressed = False
        self.setFixedSize(38, 28)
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

    def paintEvent(self, event) -> None:  # noqa: N802
        from ui.icons import paint_icon

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        rect = QRectF(1, 1, w - 2, h - 2)
        hover = self._hover

        if hover > 0.01 or self._pressed:
            if self._kind == "close":
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(qc("#FF4D7D", (0.92 if self._pressed else 0.82) * hover))
                p.drawRoundedRect(rect, 8, 8)
            else:
                p.setPen(QPen(qc("#FFD0E4", 0.12 * hover), 1.0))
                p.setBrush(qc("#FFD0E4", (0.18 if self._pressed else 0.09) * hover))
                p.drawRoundedRect(rect, 8, 8)

        restore = self._kind == "max" and self._restore_glyph()
        icon_name = "restore" if restore else {"min": "minus", "max": "square", "close": "x"}[self._kind]
        if self._kind == "close":
            color = qc("#FFFFFF", 0.82 + 0.18 * hover)
        else:
            color = QColor(
                int(188 + (255 - 188) * hover),
                int(150 + (236 - 150) * hover),
                int(180 + (245 - 180) * hover),
            )
        size = 13.0
        paint_icon(p, icon_name, QRectF((w - size) / 2, (h - size) / 2, size, size), color, 1.55)
        p.end()

    def _restore_glyph(self) -> bool:
        parent = self.parentWidget()
        checker = getattr(parent, "is_maximized", None)
        return bool(checker()) if callable(checker) else False


class TopBar(QWidget):
    """Transparent drag strip with window controls pinned to the right."""

    minimizeRequested = Signal()
    maximizeRequested = Signal()
    closeRequested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(38)
        self._maximized = False
        self._status = "Aether is ready."
        self._drag_offset = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 6, 12, 0)
        layout.setSpacing(2)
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
        """Keep the backend status hook; the strip itself stays minimal."""
        self._status = text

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
        if (
            self._drag_offset is not None
            and event.buttons() & Qt.MouseButton.LeftButton
            and not self.window().isMaximized()
        ):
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
