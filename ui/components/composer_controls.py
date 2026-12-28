from __future__ import annotations

from PySide6.QtCore import QEvent, QRectF, QSize, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QWidget

from ui.icons import paint_icon
from ui.motion import dur
from ui.painting import clamp, qc
from ui.styles.theme import font


def _mix(a: QColor, b: QColor, t: float) -> QColor:
    t = clamp(t)
    return QColor(
        int(a.red() + (b.red() - a.red()) * t),
        int(a.green() + (b.green() - a.green()) * t),
        int(a.blue() + (b.blue() - a.blue()) * t),
        int(a.alpha() + (b.alpha() - a.alpha()) * t),
    )


class SendButton(QAbstractButton):
    """Round sakura-pink send button with a right-pointing arrow."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        # Generous widget bounds keep the glow and the full circular body unclipped.
        self.setFixedSize(42, 42)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setToolTip("Send message")
        self._hover = 0.0
        self._active = 0.0
        self._pressed = False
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
        if animate and dur(220):
            self._active_anim.setDuration(dur(220))
            self._active_anim.setStartValue(self._active)
            self._active_anim.setEndValue(target)
            self._active_anim.start()
        else:
            self._active = target
            self.update()

    def enterEvent(self, event: QEvent) -> None:  # noqa: N802
        self._hover_anim.stop()
        self._hover_anim.setDuration(dur(150))
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(1.0)
        self._hover_anim.start()

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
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

        body = QRectF((w - 32) / 2, (h - 32) / 2 + press, 32, 32)
        radius = 16.0

        # Soft petal glow, a little stronger while the composer holds text.
        halo = (0.34 + 0.66 * active) * (0.7 + 0.3 * hover)
        for spread, alpha in ((6.0, 0.10), (3.2, 0.17)):
            p.setPen(QPen(qc("#FF5FA4", alpha * halo), spread))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(body.adjusted(-0.5, -0.5, 0.5, 0.5), radius, radius)

        lift = clamp(0.72 * active + 0.28 * hover)
        top = _mix(QColor("#F07CB2"), QColor("#FF9DCB"), lift)
        mid = _mix(QColor("#DD5898"), QColor("#FF64A8"), lift)
        bottom = _mix(QColor("#B33A78"), QColor("#DA3E8A"), lift)
        if press:
            top, mid, bottom = top.darker(112), mid.darker(112), bottom.darker(112)

        grad = QLinearGradient(body.topLeft(), body.bottomRight())
        grad.setColorAt(0.0, top)
        grad.setColorAt(0.52, mid)
        grad.setColorAt(1.0, bottom)
        p.setPen(QPen(qc("#FFE0EE", 0.34 + 0.24 * hover), 1.0))
        p.setBrush(grad)
        p.drawRoundedRect(body, radius, radius)

        clip = QPainterPath()
        clip.addRoundedRect(body, radius, radius)
        p.save()
        p.setClipPath(clip)
        sheen = QLinearGradient(0, body.top(), 0, body.center().y())
        sheen.setColorAt(0.0, QColor(255, 255, 255, 58))
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(sheen)
        p.drawRect(QRectF(body.left(), body.top(), body.width(), body.height() / 2))
        p.restore()

        icon_alpha = 0.72 + 0.28 * active
        icon_size = 17.0
        paint_icon(
            p,
            "arrow-right",
            QRectF(body.center().x() - icon_size / 2, body.center().y() - icon_size / 2, icon_size, icon_size),
            qc("#FFFFFF", icon_alpha),
            2.3,
        )
        p.end()


class ActionChip(QAbstractButton):
    """Small rounded pill with an icon and label, optionally a trailing chevron."""

    def __init__(
        self,
        label: str,
        icon: str,
        *,
        checkable: bool = False,
        trailing: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._label = label
        self._icon = icon
        self._trailing = trailing
        self._hover = 0.0
        self.setCheckable(checkable)
        self.setFixedHeight(30)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._font = font(12.2, 500)
        text_w = QFontMetricsF(self._font).horizontalAdvance(label)
        self._padding = 11.0
        self._icon_size = 14.0
        self._trailing_size = 12.0
        self._gap = 6.0
        extra = (self._trailing_size + self._gap) if trailing else 0.0
        width = int(self._padding * 2 + self._icon_size + self._gap + text_w + extra + 3)
        self.setFixedSize(QSize(width, 30))

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(150)
        self._anim.valueChanged.connect(self._on_hover)
        self.toggled.connect(lambda _checked: self.update())

    def _on_hover(self, value) -> None:
        self._hover = float(value)
        self.update()

    def _animate(self, target: float) -> None:
        self._anim.stop()
        self._anim.setDuration(dur(150))
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(target)
        self._anim.start()

    def enterEvent(self, event: QEvent) -> None:  # noqa: N802
        self._animate(1.0)

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        self._animate(0.0)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = float(self.width()), float(self.height())
        hover = self._hover
        checked = self.isChecked()
        pressed = self.isDown()
        rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        radius = rect.height() / 2.0

        top = _mix(QColor(46, 23, 59, 200), QColor(66, 32, 80, 226), hover)
        bottom = _mix(QColor(30, 14, 42, 210), QColor(44, 21, 60, 228), hover)
        border = _mix(QColor(255, 150, 200, 44), QColor(255, 170, 212, 104), hover)
        icon_color = _mix(QColor("#C89DBB"), QColor("#FFE4F1"), hover)
        text_color = _mix(QColor("#D9BAD0"), QColor("#FFF4F9"), hover)
        if checked:
            top = _mix(QColor("#FF78B6"), QColor("#FF94C8"), hover)
            bottom = _mix(QColor("#D9438E"), QColor("#EC5AA2"), hover)
            border = _mix(QColor(255, 220, 236, 168), QColor(255, 236, 245, 214), hover)
            icon_color = QColor("#FFFFFF")
            text_color = QColor("#FFFFFF")
        if pressed:
            top, bottom = top.darker(112), bottom.darker(112)

        fill = QLinearGradient(0, 0, 0, h)
        fill.setColorAt(0.0, top)
        fill.setColorAt(1.0, bottom)
        p.setPen(QPen(border, 1.0))
        p.setBrush(fill)
        p.drawRoundedRect(rect, radius, radius)

        cx = self._padding
        icon_rect = QRectF(cx, (h - self._icon_size) / 2.0, self._icon_size, self._icon_size)
        paint_icon(p, self._icon, icon_rect, icon_color, 1.8)
        p.setFont(self._font)
        p.setPen(text_color)
        text_x = cx + self._icon_size + self._gap
        trailing_w = (self._trailing_size + self._gap) if self._trailing else 0.0
        p.drawText(
            QRectF(text_x, 0, w - text_x - self._padding - trailing_w + 4, h),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._label,
        )
        if self._trailing:
            chev_rect = QRectF(
                w - self._padding - self._trailing_size + 1.0,
                (h - self._trailing_size) / 2.0,
                self._trailing_size,
                self._trailing_size,
            )
            paint_icon(p, self._trailing, chev_rect, _mix(icon_color, QColor("#FFFFFF"), 0.25), 1.9)
        p.end()


class ModelSelector(QAbstractButton):
    """Compact teal pill that shows the active model and opens the picker."""

    def __init__(self, label: str = "Sakura-1 \u00b7 Preview", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setText(label)
        self._hover = 0.0
        self._font = font(11.8, 500)
        text_w = QFontMetricsF(self._font).horizontalAdvance(label)
        self._pad = 11.0
        self._icon = 14.0
        self._gap = 6.0
        self._chev = 12.0
        width = int(self._pad * 2 + self._icon + self._gap + text_w + 4 + self._chev + 2)
        self.setFixedSize(QSize(width, 30))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setToolTip("Current model: Sakura-1 (preview). Model switching isn't connected yet.")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(150)
        self._anim.valueChanged.connect(self._on_hover)

    def _on_hover(self, value) -> None:
        self._hover = float(value)
        self.update()

    def _animate(self, target: float) -> None:
        self._anim.stop()
        self._anim.setDuration(dur(150))
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(target)
        self._anim.start()

    def enterEvent(self, event: QEvent) -> None:  # noqa: N802
        self._animate(1.0)

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        self._animate(0.0)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = float(self.width()), float(self.height())
        hover = self._hover
        pressed = self.isDown()
        rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        radius = rect.height() / 2.0

        if hover > 0.01:
            p.setPen(QPen(qc("#5FE7E0", 0.16 * hover), 4.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(rect.adjusted(1.0, 1.0, -1.0, -1.0), radius, radius)

        top = _mix(QColor(30, 68, 78, 206), QColor(42, 100, 108, 226), hover)
        bottom = _mix(QColor(18, 36, 48, 214), QColor(26, 58, 68, 230), hover)
        border = _mix(QColor(95, 231, 224, 108), QColor(178, 248, 242, 216), hover)
        if pressed:
            top, bottom = top.darker(112), bottom.darker(112)
        fill = QLinearGradient(0, 0, 0, h)
        fill.setColorAt(0.0, top)
        fill.setColorAt(1.0, bottom)
        p.setPen(QPen(border, 1.0))
        p.setBrush(fill)
        p.drawRoundedRect(rect, radius, radius)

        icon_rect = QRectF(self._pad, (h - self._icon) / 2.0, self._icon, self._icon)
        paint_icon(p, "cpu", icon_rect, _mix(QColor("#8FEDE6"), QColor("#E6FFFC"), hover), 1.7)

        p.setFont(self._font)
        p.setPen(_mix(QColor("#DDFBF8"), QColor("#FFFFFF"), hover))
        text_x = self._pad + self._icon + self._gap
        text_right = w - self._pad - self._chev - 4
        p.drawText(
            QRectF(text_x, 0, text_right - text_x, h),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self.text(),
        )

        chev_rect = QRectF(w - self._pad - self._chev, (h - self._chev) / 2.0, self._chev, self._chev)
        paint_icon(p, "chevron-down", chev_rect, _mix(QColor("#7FD8D3"), QColor("#E6FFFC"), hover), 1.9)
        p.end()
