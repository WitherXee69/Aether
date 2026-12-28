from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from ui.icons import IconButton, paint_icon
from ui.motion import dur
from ui.painting import clamp, qc
from ui.styles.theme import font

from .composer_controls import ActionChip, ModelSelector, SendButton, _mix
from .composer_toolbar import AttachMenuRow, AttachmentsMenu, ComposerToolbar


class MessageComposer(QWidget):
    """Two-row composer: text field above a toolbar with model and attachments."""

    messageSubmitted = Signal(str)
    attachmentRequested = Signal()
    foldersRequested = Signal()
    microphoneRequested = Signal()
    modelSelectorRequested = Signal()
    webSearchToggled = Signal(bool)
    researchToggled = Signal(bool)
    connectAppRequested = Signal()
    typingStarted = Signal()
    typingPulsed = Signal()
    focusChanged = Signal(bool)

    HEIGHT = 132

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumWidth(420)
        self.setFixedHeight(self.HEIGHT)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._focus = 0.0
        self._hover = 0.0
        self._focused = False
        self._hovered = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 13, 12, 10)
        layout.setSpacing(2)

        self.input = QLineEdit()
        self.input.setObjectName("composerInput")
        self.input.setPlaceholderText("Message Aether \u2014 ask, plan, or attach a file\u2026")
        self.input.setFont(font(14.5, 400))
        self.input.setClearButtonEnabled(False)
        self.input.setAttribute(Qt.WidgetAttribute.WA_MacShowFocusRect, False)
        self.input.returnPressed.connect(self._submit)
        self.input.textChanged.connect(self._on_text_changed)
        self.input.textEdited.connect(self._on_text_edited)
        self.input.installEventFilter(self)
        layout.addWidget(self.input, 1)

        self.toolbar = ComposerToolbar()
        self.mic_button = IconButton("mic", 32, 18, "#C89DBB", "#FFE4F1")
        self.mic_button.setToolTip("Voice input (not connected)")
        self.mic_button.clicked.connect(self.microphoneRequested)
        self.send_button = SendButton()
        self.send_button.clicked.connect(self._submit)
        self.toolbar.add_trailing(self.mic_button)
        self.toolbar.add_trailing(self.send_button)
        layout.addWidget(self.toolbar)

        self.toolbar.attachmentRequested.connect(self.attachmentRequested)
        self.toolbar.foldersRequested.connect(self.foldersRequested)
        self.toolbar.webSearchToggled.connect(self.webSearchToggled)
        self.toolbar.researchToggled.connect(self.researchToggled)
        self.toolbar.connectAppRequested.connect(self.connectAppRequested)
        self.toolbar.modelSelectorRequested.connect(self.modelSelectorRequested)

        self._focus_anim = QVariantAnimation(self)
        self._focus_anim.setDuration(220)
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

    def set_companion_name(self, name: str) -> None:
        cleaned = " ".join(str(name or "").split()) or "Aether"
        self.input.setPlaceholderText(f"Message {cleaned} \u2014 ask, plan, or attach a file\u2026")

    def setEnabled(self, enabled: bool) -> None:  # noqa: N802
        super().setEnabled(enabled)
        self.input.setEnabled(enabled)

    # -------------------------------------------------------------- internals

    def _on_text_changed(self, text: str) -> None:
        self.send_button.set_active(bool(text.strip()))
        if text:
            self.typingStarted.emit()

    def _on_text_edited(self, _text: str) -> None:
        self.typingPulsed.emit()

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
        duration = dur(220)
        if duration == 0:
            self._focus = 1.0 if focused else 0.0
            self.update()
        else:
            self._focus_anim.setDuration(duration)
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
        duration = dur(170)
        if duration == 0:
            self._hover = target
            self.update()
            return
        self._hover_anim.setDuration(duration)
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
        body = QRectF(4, 4, w - 8, h - 8)
        radius = 24.0

        # Ambient petal glow (stronger on focus).
        glow_amt = 0.2 + 0.8 * focus + 0.24 * hover
        for spread, alpha in ((8.0, 0.045), (4.2, 0.075), (1.8, 0.11)):
            p.setPen(QPen(qc("#FF6FAE", alpha * glow_amt), spread))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(body.adjusted(-1, -1, 1, 1), radius + 1, radius + 1)

        # Translucent midnight-plum body.
        fill = QLinearGradient(body.left(), body.top(), body.left(), body.bottom())
        fill.setColorAt(0.0, QColor(38, 18, 50, 236))
        fill.setColorAt(0.55, QColor(27, 12, 38, 240))
        fill.setColorAt(1.0, QColor(19, 8, 28, 244))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fill)
        p.drawRoundedRect(body, radius, radius)

        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(body, radius, radius)
        p.setClipPath(clip)

        # Sakura wash from the upper-left, neon teal breath in the lower-right.
        pink_wash = QRadialGradient(QPointF(body.left() + body.width() * 0.06, body.top()), body.width() * 0.5)
        pink_wash.setColorAt(0.0, QColor(255, 111, 174, int(26 + 30 * focus + 12 * hover)))
        pink_wash.setColorAt(0.55, QColor(255, 111, 174, int(8 + 8 * focus)))
        pink_wash.setColorAt(1.0, QColor(255, 111, 174, 0))
        p.fillRect(body, pink_wash)

        teal_wash = QRadialGradient(QPointF(body.right(), body.bottom()), body.width() * 0.42)
        teal_wash.setColorAt(0.0, QColor(95, 231, 224, 30))
        teal_wash.setColorAt(0.5, QColor(95, 231, 224, 8))
        teal_wash.setColorAt(1.0, QColor(95, 231, 224, 0))
        p.fillRect(body, teal_wash)

        # Top inner highlight drifting from pink to teal.
        top_line = QLinearGradient(body.left(), 0, body.right(), 0)
        top_line.setColorAt(0.0, QColor(255, 210, 232, 16))
        top_line.setColorAt(0.3, QColor(255, 220, 238, int(34 + 38 * max(focus, hover))))
        top_line.setColorAt(0.78, QColor(190, 240, 238, int(16 + 22 * max(focus, hover))))
        top_line.setColorAt(1.0, QColor(190, 240, 238, 10))
        p.setPen(QPen(top_line, 1.1))
        p.drawLine(QPointF(body.left() + 16, body.top() + 0.9), QPointF(body.right() - 16, body.top() + 0.9))
        p.restore()

        # Border shifting from sakura pink to cyber teal.
        base = QColor(255, 150, 198, 58)
        hovered = QColor(255, 170, 212, 104)
        focused = QColor(255, 166, 210, 188)
        border = _mix(_mix(base, hovered, hover), focused, focus)
        border_grad = QLinearGradient(body.topLeft(), body.bottomRight())
        border_grad.setColorAt(0.0, _mix(border, QColor(255, 232, 243), 0.2 + 0.22 * focus))
        border_grad.setColorAt(0.5, border)
        border_grad.setColorAt(1.0, _mix(border, QColor(95, 231, 224), 0.28 + 0.12 * focus))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(border_grad, 1.05 + 0.25 * focus))
        p.drawRoundedRect(body, radius, radius)
        p.end()
