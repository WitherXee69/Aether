from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QVBoxLayout, QWidget

from ui.icons import paint_icon
from ui.motion import dur
from ui.painting import qc
from ui.styles.theme import font
from .composer_controls import ActionChip, ModelSelector, _mix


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
