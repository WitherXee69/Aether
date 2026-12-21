from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from ui.icons import IconButton, paint_icon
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


class AttachMenuRow(QAbstractButton):
    """Hover-painted action row inside the attachments popup."""

    def __init__(
        self,
        title: str,
        subtitle: str,
        icon: str,
        accent: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._title = title
        self._subtitle = subtitle
        self._icon = icon
        self._accent = QColor(accent)
        self._hover = 0.0
        self._title_font = font(13.2, 600)
        self._sub_font = font(11.2, 400)
        self.setFixedHeight(52)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(140)
        self._anim.valueChanged.connect(self._on_hover)

    def _on_hover(self, value) -> None:
        self._hover = float(value)
        self.update()

    def _animate(self, target: float) -> None:
        if abs(target - self._hover) < 0.01:
            return
        self._anim.stop()
        self._anim.setDuration(dur(140))
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(target)
        self._anim.start()

    def enterEvent(self, event: QEvent) -> None:  # noqa: N802
        self._animate(1.0)

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        self._animate(1.0 if self.hasFocus() else 0.0)

    def focusInEvent(self, event) -> None:  # noqa: N802
        super().focusInEvent(event)
        self._animate(1.0)

    def focusOutEvent(self, event) -> None:  # noqa: N802
        super().focusOutEvent(event)
        self._animate(1.0 if self.underMouse() else 0.0)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = float(self.width()), float(self.height())
        hover = self._hover
        accent = self._accent
        rect = QRectF(1.0, 1.0, w - 2.0, h - 2.0)
        radius = 12.0

        if hover > 0.01:
            wash = QLinearGradient(rect.topLeft(), rect.bottomRight())
            wash.setColorAt(0.0, QColor(255, 111, 174, int(30 * hover)))
            wash.setColorAt(1.0, QColor(accent.red(), accent.green(), accent.blue(), int(16 * hover)))
            p.setPen(QPen(QColor(255, 172, 214, int(96 * hover)), 1.0))
            p.setBrush(wash)
            p.drawRoundedRect(rect, radius, radius)

        # Accent icon tile.
        tile = QRectF(13.0, (h - 30.0) / 2.0, 30.0, 30.0)
        tile_fill = QLinearGradient(tile.topLeft(), tile.bottomRight())
        tile_fill.setColorAt(0.0, QColor(accent.red(), accent.green(), accent.blue(), int(64 + 38 * hover)))
        tile_fill.setColorAt(1.0, QColor(34, 15, 46, 210))
        p.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), int(112 + 60 * hover)), 1.0))
        p.setBrush(tile_fill)
        p.drawRoundedRect(tile, 9.0, 9.0)
        icon_size = 15.0
        paint_icon(
            p,
            self._icon,
            QRectF(
                tile.center().x() - icon_size / 2.0,
                tile.center().y() - icon_size / 2.0,
                icon_size,
                icon_size,
            ),
            _mix(accent.lighter(150), QColor("#FFFFFF"), 0.45 * hover),
            1.8,
        )

        text_x = 54.0
        text_w = w - text_x - 12.0
        p.setFont(self._title_font)
        p.setPen(_mix(QColor("#F4E1EE"), QColor("#FFFFFF"), hover))
        p.drawText(
            QRectF(text_x, 8.0, text_w, 19.0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._title,
        )
        p.setFont(self._sub_font)
        p.setPen(_mix(QColor("#BC9BB5"), QColor("#F0D6E5"), hover))
        p.drawText(
            QRectF(text_x, 26.0, text_w, 17.0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._subtitle,
        )
        p.end()


class AttachmentsMenu(QWidget):
    """Compact popup menu with file and folder attachment options."""

    filesSelected = Signal()
    folderSelected = Signal()

    WIDTH = 278
    PADDING = 8
    GAP = 4

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(
            parent,
            Qt.WindowType.Popup
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        height = self.PADDING * 2 + 52 * 2 + self.GAP
        self.setFixedSize(self.WIDTH, height)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(self.PADDING, self.PADDING, self.PADDING, self.PADDING)
        layout.setSpacing(self.GAP)
        self.files_row = AttachMenuRow("Files", "Attach documents or images", "paperclip", "#FF6FAE")
        self.folder_row = AttachMenuRow("Folder", "Add a folder as project context", "folder", "#5FE7E0")
        layout.addWidget(self.files_row)
        layout.addWidget(self.folder_row)

        self.files_row.clicked.connect(self._choose_files)
        self.folder_row.clicked.connect(self._choose_folder)

    def _choose_files(self) -> None:
        self.close()
        self.filesSelected.emit()

    def _choose_folder(self) -> None:
        self.close()
        self.folderSelected.emit()

    def show_above(self, anchor: QWidget) -> None:
        pos = anchor.mapToGlobal(QPoint(0, 0))
        screen = anchor.screen()
        x = pos.x() - 8
        y = pos.y() - self.height() - 10
        if screen is not None:
            avail = screen.availableGeometry()
            x = max(avail.left() + 8, min(avail.right() - self.width() - 8, x))
            if y < avail.top() + 8:
                y = pos.y() + anchor.height() + 10
        self.move(x, y)
        self.files_row.setFocus(Qt.FocusReason.PopupFocusReason)
        self.show()
        self.raise_()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self.close()
            event.accept()
            return
        rows = (self.files_row, self.folder_row)
        if key in (Qt.Key.Key_Down, Qt.Key.Key_Up, Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            current = self.focusWidget()
            index = rows.index(current) if current in rows else 0
            step = 1 if key in (Qt.Key.Key_Down, Qt.Key.Key_Tab) else -1
            rows[(index + step) % len(rows)].setFocus(Qt.FocusReason.TabFocusReason)
            event.accept()
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            current = self.focusWidget()
            if current in rows:
                current.click()
            event.accept()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        rect = QRectF(2.0, 2.0, w - 4.0, h - 4.0)
        radius = 16.0

        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(255, 111, 174, 40), 4.0))
        p.drawRoundedRect(rect.adjusted(2.0, 2.0, -2.0, -2.0), radius, radius)

        fill = QLinearGradient(0.0, 0.0, 0.0, h)
        fill.setColorAt(0.0, QColor(44, 21, 58, 250))
        fill.setColorAt(1.0, QColor(24, 10, 36, 252))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fill)
        p.drawRoundedRect(rect.adjusted(1.0, 1.0, -1.0, -1.0), radius - 1, radius - 1)

        border = QLinearGradient(rect.topLeft(), rect.bottomRight())
        border.setColorAt(0.0, QColor(255, 186, 222, 186))
        border.setColorAt(0.55, QColor(176, 116, 198, 112))
        border.setColorAt(1.0, QColor(95, 231, 224, 148))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(border, 1.1))
        p.drawRoundedRect(rect.adjusted(1.0, 1.0, -1.0, -1.0), radius - 1, radius - 1)
        p.end()


class ComposerToolbar(QWidget):
    """Row of attachment actions, search toggles and the model pill."""

    attachmentRequested = Signal()
    foldersRequested = Signal()
    webSearchToggled = Signal(bool)
    researchToggled = Signal(bool)
    connectAppRequested = Signal()
    modelSelectorRequested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        # 44px tall so the 42px send button never clips against the toolbar edge.
        self.setFixedHeight(44)
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 1, 0, 1)
        self._layout.setSpacing(6)

        self.attachments_chip = ActionChip("Attachments", "paperclip", trailing="chevron-down")
        self.attachments_chip.setToolTip("Add files or a folder (preview)")
        self.attach_chip = self.attachments_chip  # backwards-compatible alias
        self.web_chip = ActionChip("Web search", "globe", checkable=True)
        self.web_chip.setToolTip("Toggle web search mode (preview only)")
        self.research_chip = ActionChip("Research", "search", checkable=True)
        self.research_chip.setToolTip("Toggle deep research mode (preview only)")
        self.connect_chip = ActionChip("Connect", "link")
        self.connect_chip.setToolTip("Connect an app (not connected in this preview)")
        self.model_chip = ModelSelector("Sakura-1 \u00b7 Preview")

        self.attachments_menu = AttachmentsMenu(self)
        self.attachments_menu.filesSelected.connect(self.attachmentRequested)
        self.attachments_menu.folderSelected.connect(self.foldersRequested)

        divider = QWidget()
        divider.setFixedSize(1, 18)
        divider.setStyleSheet("background: rgba(255, 150, 200, 0.22); border-radius: 0px;")
        divider.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        for widget in (
            self.attachments_chip,
            divider,
            self.web_chip,
            self.research_chip,
            self.connect_chip,
        ):
            self._layout.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter)
        self._layout.addStretch(1)
        self._layout.addWidget(self.model_chip, 0, Qt.AlignmentFlag.AlignVCenter)

        self.attachments_chip.clicked.connect(self.toggle_attachments_menu)
        self.web_chip.toggled.connect(self.webSearchToggled)
        self.research_chip.toggled.connect(self.researchToggled)
        self.connect_chip.clicked.connect(self.connectAppRequested)
        self.model_chip.clicked.connect(self.modelSelectorRequested)

    def toggle_attachments_menu(self) -> None:
        if self.attachments_menu.isVisible():
            self.attachments_menu.close()
        else:
            self.attachments_menu.show_above(self.attachments_chip)

    def add_trailing(self, widget: QWidget) -> None:
        self._layout.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter)

    def web_search_enabled(self) -> bool:
        return self.web_chip.isChecked()

    def research_enabled(self) -> bool:
        return self.research_chip.isChecked()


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
