"""Bottom message composer: attachment, text input, microphone and send."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QLineEdit, QWidget

from ui.icons import IconButton, paint_icon
from ui.motion import dur
from ui.painting import clamp, qc
from ui.styles import colors
from ui.styles.theme import font


class SendButton(QAbstractButton):
    """Glowing paper-plane send button."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(54, 54)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setToolTip("Send message")
        self._hover = 0.0
        self._active = 0.0
        self._pressed = False
        self._hovered = False
        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(150)
        self._hover_anim.valueChanged.connect(self._on_hover)
        self._active_anim = QVariantAnimation(self)
        self._active_anim.setDuration(220)
        self._active_anim.valueChanged.connect(self._on_active)

    def _on_hover(self, value) -> None:
        self._hover = float(value)
        self.update()

    def _on_active(self, value) -> None:
        self._active = float(value)
        self.update()

    def set_active(self, active: bool, *, animate: bool = True) -> None:
        target = 1.0 if active else 0.0
        if target == self._active:
            return
        self._active_anim.stop()
        if animate:
            self._active_anim.setDuration(dur(220))
            self._active_anim.setStartValue(self._active)
            self._active_anim.setEndValue(target)
            self._active_anim.start()
        else:
            self._active = target
            self.update()

    def enterEvent(self, event: QEvent) -> None:  # noqa: N802
        self._hovered = True
        self._hover_anim.stop()
        self._hover_anim.setDuration(dur(150))
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(1.0)
        self._hover_anim.start()

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        self._hovered = False
        self._hover_anim.stop()
        self._hover_anim.setDuration(dur(180))
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(0.0)
        self._hover_anim.start()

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
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        active = self._active
        hover = self._hover
        press = 1.0 if self._pressed else 0.0

        inner = QRectF(5, 5, w - 10, h - 10)
        if press:
            inner.translate(0, 1)
        radius = 15.0

        # Outer glow grows with availability and hover.
        glow_strength = (0.28 + 0.72 * active) * (0.75 + 0.25 * hover)
        for spread, alpha in ((6.0, 0.10), (3.2, 0.18), (1.4, 0.28)):
            pen = QPen(qc("#2BBEFF" if not press else "#1E8CFF", alpha * glow_strength), spread)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(inner.adjusted(-1, -1, 1, 1), radius + 1, radius + 1)

        # Button body.
        grad = QLinearGradient(inner.topLeft(), inner.bottomRight())
        if active > 0.01:
            top = _mix(QColor("#2C7FE0"), QColor("#3BD8FF"), hover * 0.6)
            mid = _mix(QColor("#2765D8"), QColor("#2E8CFF"), hover * 0.5)
            bottom = _mix(QColor("#2C4CC9"), QColor("#4B6BFF"), hover * 0.45)
            if press:
                top, mid, bottom = top.darker(118), mid.darker(118), bottom.darker(118)
            grad.setColorAt(0.0, _mix(QColor(38, 78, 120), top, active))
            grad.setColorAt(0.55, _mix(QColor(30, 62, 104), mid, active))
            grad.setColorAt(1.0, _mix(QColor(34, 54, 112), bottom, active))
        else:
            grad.setColorAt(0.0, QColor(38, 78, 120))
            grad.setColorAt(0.55, QColor(30, 62, 104))
            grad.setColorAt(1.0, QColor(34, 54, 112))
        p.setPen(QPen(qc("#8FE6FF", (0.22 + 0.55 * active) * (0.8 + 0.2 * hover)), 1.1))
        p.setBrush(grad)
        p.drawRoundedRect(inner, radius, radius)

        # Top sheen.
        sheen = QLinearGradient(0, inner.top(), 0, inner.center().y())
        sheen.setColorAt(0.0, QColor(255, 255, 255, int(46 * (0.35 + 0.65 * active))))
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(sheen)
        p.drawRoundedRect(inner.adjusted(1.2, 1.2, -1.2, -1.2), radius - 1, radius - 1)

        icon_alpha = 0.5 + 0.5 * active
        paint_icon(p, "send", QRectF(inner.x() + 12, inner.y() + 12, 22, 22), qc("#FFFFFF", icon_alpha), 1.95)
        p.end()


def _mix(a: QColor, b: QColor, t: float) -> QColor:
    t = clamp(t)
    return QColor(
        int(a.red() + (b.red() - a.red()) * t),
        int(a.green() + (b.green() - a.green()) * t),
        int(a.blue() + (b.blue() - a.blue()) * t),
        int(a.alpha() + (b.alpha() - a.alpha()) * t),
    )


class MessageComposer(QWidget):
    """Rounded, glowing message input ready to be wired to a conversation engine."""

    messageSubmitted = Signal(str)
    attachmentRequested = Signal()
    microphoneRequested = Signal()
    typingStarted = Signal()
    focusChanged = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumWidth(320)
        self.setFixedHeight(78)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._focus = 0.0
        self._hover = 0.0
        self._focused = False
        self._hovered = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 10, 10, 10)
        layout.setSpacing(2)

        self.attach_button = IconButton("paperclip", 40, 21, "#9DB1D3", "#DFF4FF")
        self.attach_button.setToolTip("Attach a file")
        self.attach_button.clicked.connect(self.attachmentRequested)
        layout.addWidget(self.attach_button, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addSpacing(4)

        self.input = QLineEdit()
        self.input.setObjectName("composerInput")
        self.input.setPlaceholderText("Ask Aether anything...")
        self.input.setFont(font(15.5, 400))
        self.input.setClearButtonEnabled(False)
        self.input.setAttribute(Qt.WidgetAttribute.WA_MacShowFocusRect, False)
        self.input.returnPressed.connect(self._submit)
        self.input.textChanged.connect(self._on_text_changed)
        self.input.installEventFilter(self)
        layout.addWidget(self.input, 1)

        self.mic_button = IconButton("mic", 40, 21, "#9DB1D3", "#DFF4FF")
        self.mic_button.setToolTip("Voice input (not connected)")
        self.mic_button.clicked.connect(self.microphoneRequested)
        layout.addWidget(self.mic_button, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addSpacing(4)

        self.send_button = SendButton()
        self.send_button.clicked.connect(self._submit)
        layout.addWidget(self.send_button, 0, Qt.AlignmentFlag.AlignVCenter)

        self._focus_anim = QVariantAnimation(self)
        self._focus_anim.setDuration(230)
        self._focus_anim.valueChanged.connect(self._on_focus_anim)
        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(170)
        self._hover_anim.valueChanged.connect(self._on_hover_anim)

    # ------------------------------------------------------------------ API

    def text(self) -> str:
        return self.input.text()

    def set_text(self, text: str) -> None:
        self.input.setText(text)
        self.input.setCursorPosition(len(text))

    def insert_text(self, text: str) -> None:
        """Replace the draft with ``text`` and focus the input."""
        self.input.setText(text)
        self.input.setCursorPosition(len(text))
        self.focus_input()

    def focus_input(self) -> None:
        self.input.setFocus(Qt.FocusReason.ShortcutFocusReason)

    def clear(self) -> None:
        self.input.clear()

    def setEnabled(self, enabled: bool) -> None:  # noqa: N802
        super().setEnabled(enabled)
        self.input.setEnabled(enabled)

    # -------------------------------------------------------------- internals

    def _on_text_changed(self, text: str) -> None:
        self.send_button.set_active(bool(text.strip()))
        if text:
            self.typingStarted.emit()

    def _submit(self) -> None:
        text = self.input.text().strip()
        if not text:
            return
        self.input.clear()
        self.messageSubmitted.emit(text)
        self.focus_input()

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if watched is self.input:
            if event.type() == QEvent.Type.FocusIn:
                self._set_focused(True)
            elif event.type() == QEvent.Type.FocusOut:
                self._set_focused(False)
        return super().eventFilter(watched, event)

    def _set_focused(self, focused: bool) -> None:
        self._focused = focused
        self._focus_anim.stop()
        self._focus_anim.setDuration(dur(230))
        self._focus_anim.setStartValue(self._focus)
        self._focus_anim.setEndValue(1.0 if focused else 0.0)
        self._focus_anim.start()
        self.focusChanged.emit(focused)

    def _on_focus_anim(self, value) -> None:
        self._focus = float(value)
        self.update()

    def _on_hover_anim(self, value) -> None:
        self._hover = float(value)
        self.update()

    def _animate_hover(self, target: float) -> None:
        self._hover_anim.stop()
        self._hover_anim.setDuration(dur(170))
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(target)
        self._hover_anim.start()

    def enterEvent(self, event: QEvent) -> None:  # noqa: N802
        self._hovered = True
        self._animate_hover(1.0)

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        self._hovered = False
        self._animate_hover(0.0)

    # --------------------------------------------------------------- painting

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        focus, hover = self._focus, self._hover
        body = QRectF(6, 6, w - 12, h - 12)
        radius = 22.0

        # Outer glow (stronger on focus).
        glow_amt = 0.25 + 0.75 * focus + 0.2 * hover
        for spread, alpha in ((9.0, 0.045), (5.0, 0.075), (2.2, 0.11)):
            p.setPen(QPen(qc(colors.CYAN, alpha * glow_amt), spread))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(body.adjusted(-1, -1, 1, 1), radius + 1, radius + 1)

        # Translucent dark body.
        fill = QLinearGradient(body.left(), body.top(), body.right(), body.bottom())
        fill.setColorAt(0.0, QColor(15, 27, 45, 238))
        fill.setColorAt(0.55, QColor(13, 23, 39, 240))
        fill.setColorAt(1.0, QColor(14, 24, 44, 240))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fill)
        p.drawRoundedRect(body, radius, radius)

        # Inner top highlight line.
        p.save()
        p.setClipPath(_rounded_clip(body, radius))
        top_line = QLinearGradient(body.left(), 0, body.right(), 0)
        top_line.setColorAt(0.0, QColor(120, 220, 255, 0))
        top_line.setColorAt(0.25, QColor(120, 220, 255, int(30 + 60 * focus)))
        top_line.setColorAt(0.7, QColor(90, 160, 255, int(18 + 30 * focus)))
        top_line.setColorAt(1.0, QColor(120, 220, 255, 0))
        p.setPen(QPen(top_line, 1.2))
        p.drawLine(QPointF(body.left() + 10, body.top() + 0.8), QPointF(body.right() - 10, body.top() + 0.8))

        # Soft cyan wash at the edges when focused.
        if focus > 0.01:
            wash = QLinearGradient(body.left(), 0, body.right(), 0)
            wash.setColorAt(0.0, qc(colors.CYAN, 0.075 * focus))
            wash.setColorAt(0.3, qc(colors.CYAN, 0.012 * focus))
            wash.setColorAt(0.75, qc(colors.BLUE, 0.012 * focus))
            wash.setColorAt(1.0, qc(colors.CYAN, 0.06 * focus))
            p.fillRect(body, wash)
        p.restore()

        # Border.
        base = QColor(45, 92, 132, 225)
        bright = QColor(64, 208, 255, 255)
        border = _mix(_mix(base, QColor(70, 140, 190, 235), hover * 0.6), bright, focus)
        border_grad = QLinearGradient(body.left(), body.top(), body.right(), body.bottom())
        left_color = _mix(border, QColor(130, 232, 255), 0.25 * focus)
        border_grad.setColorAt(0.0, left_color)
        border_grad.setColorAt(0.5, border)
        border_grad.setColorAt(1.0, border)
        p.setPen(QPen(border_grad, 1.2 + 0.35 * focus))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(body, radius, radius)
        p.end()


def _rounded_clip(rect: QRectF, radius: float):
    from PySide6.QtGui import QPainterPath

    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    return path
