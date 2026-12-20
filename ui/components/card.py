"""Collapsible glass card primitives used by the right information panel."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from ui.icons import IconWidget, paint_icon
from ui.motion import dur
from ui.styles import colors
from ui.styles.theme import font
from .common import make_label


class _Chevron(QWidget):
    """Chevron that rotates between expanded (up) and collapsed (down)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(22, 22)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._progress = 1.0  # 1 = expanded (points up)
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(240)
        self._anim.setEasingCurve(QEasingCurve(QEasingCurve.Type.OutCubic))
        self._anim.valueChanged.connect(self._on_value)

    def _on_value(self, value) -> None:
        self._progress = float(value)
        self.update()

    def set_expanded(self, expanded: bool, *, animate: bool = True) -> None:
        target = 1.0 if expanded else 0.0
        self._anim.stop()
        if animate:
            self._anim.setDuration(dur(240))
            self._anim.setStartValue(self._progress)
            self._anim.setEndValue(target)
            self._anim.start()
        else:
            self._progress = target
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        p.translate(w / 2.0, h / 2.0)
        p.rotate(180.0 * self._progress)
        s = min(w, h) * 0.74
        paint_icon(p, "chevron-down", QRectF(-s / 2.0, -s / 2.0, s, s), QColor(colors.TEXT_SECONDARY), 2.0)
        p.end()


class CardHeader(QWidget):
    """Clickable header row with leading icon/dot, title and chevron."""

    clicked = Signal()

    def __init__(
        self,
        title: str,
        *,
        icon: str | None = None,
        icon_color: str = colors.CYAN,
        dot_color: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setFixedHeight(46)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._hover = False
        self._compact = False
        self._icon: IconWidget | None = None
        self._extra_gap_index: int | None = None

        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(18, 12, 10, 2)
        self._layout.setSpacing(0)

        if icon is not None:
            self._icon = IconWidget(icon, 20, icon_color, 1.9)
            self._layout.addWidget(self._icon, 0, Qt.AlignmentFlag.AlignVCenter)
            self._layout.addSpacing(9)
        elif dot_color is not None:
            from .status_dot import PulseDot

            self._layout.addWidget(PulseDot(dot_color, 18), 0, Qt.AlignmentFlag.AlignVCenter)
            self._layout.addSpacing(6)

        self._title = make_label(title, font(15.5, 600), colors.TEXT_PRIMARY)
        self._layout.addWidget(self._title, 0, Qt.AlignmentFlag.AlignVCenter)
        self._layout.addStretch(1)

        self.chevron = _Chevron()
        self._layout.addWidget(self.chevron, 0, Qt.AlignmentFlag.AlignVCenter)

    def add_extra(self, widget: QWidget, gap: int = 8) -> None:
        """Insert a widget between the title and the chevron."""
        count = self._layout.count()
        self._layout.insertWidget(count - 1, widget, 0, Qt.AlignmentFlag.AlignVCenter)
        self._layout.insertSpacing(count - 1, gap)
        self._extra_gap_index = count - 1

    def set_expanded(self, expanded: bool, *, animate: bool = True) -> None:
        self.chevron.set_expanded(expanded, animate=animate)

    def set_compact(self, compact: bool) -> None:
        """Tighten spacing and typography for narrower panels."""
        compact = bool(compact)
        if compact == self._compact:
            return
        self._compact = compact
        self.setFixedHeight(40 if compact else 46)
        if compact:
            self._layout.setContentsMargins(14, 10, 8, 2)
        else:
            self._layout.setContentsMargins(18, 12, 10, 2)
        if self._icon is not None:
            side = 18 if compact else 20
            self._icon.setFixedSize(side, side)
        spacer = self._layout.itemAt(1)
        if spacer is not None and spacer.spacerItem() is not None:
            spacer.spacerItem().changeSize(7 if compact else (6 if self._icon is None else 9), 0)
        self._title.setFont(font(14.5 if compact else 15.5, 600))
        chevron_side = 20 if compact else 22
        self.chevron.setFixedSize(chevron_side, chevron_side)
        if self._extra_gap_index is not None:
            gap_item = self._layout.itemAt(self._extra_gap_index)
            if gap_item is not None and gap_item.spacerItem() is not None:
                gap_item.spacerItem().changeSize(2 if compact else 8, 0)
        self._layout.invalidate()
        self.updateGeometry()

    def enterEvent(self, event: QEvent) -> None:  # noqa: N802
        self._hover = True
        self.update()

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        self._hover = False
        self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class CollapsibleCard(QWidget):
    """Rounded glass card whose body can fold away smoothly."""

    expandedChanged = Signal(bool)

    def __init__(self, header: CardHeader, body: QWidget, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.header = header
        self.body = body
        self._expanded = True
        self._anim_running = False

        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(header)
        layout.addWidget(body)
        self._layout = layout

        header.clicked.connect(self.toggle)

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(260)
        self._anim.setEasingCurve(QEasingCurve(QEasingCurve.Type.OutCubic))
        self._anim.valueChanged.connect(self._on_anim_value)
        self._anim.finished.connect(self._on_anim_finished)

    def is_expanded(self) -> bool:
        return self._expanded

    def toggle(self) -> None:
        self.set_expanded(not self._expanded)

    def set_expanded(self, expanded: bool, *, animate: bool = True) -> None:
        expanded = bool(expanded)
        if expanded == self._expanded and not self._anim_running:
            return
        self._expanded = expanded
        self.header.set_expanded(expanded, animate=animate and dur(1) > 0)

        target_height = self.body.sizeHint().height() if expanded else 0
        if not animate or not dur(1):
            self._anim.stop()
            self._anim_running = False
            self.body.setMaximumHeight(16777215 if expanded else 0)
            self.body.setVisible(expanded)
            self.updateGeometry()
            self.expandedChanged.emit(expanded)
            return

        start_height = self.body.height() if self.body.isVisible() else 0
        self._anim.stop()
        self._anim_running = True
        if expanded:
            self.body.setVisible(True)
            self.body.setMaximumHeight(0)
        self._anim.setStartValue(float(start_height))
        self._anim.setEndValue(float(target_height))
        self._anim.start()
        self.expandedChanged.emit(expanded)

    def _on_anim_value(self, value) -> None:
        self.body.setMaximumHeight(max(0, int(value)))

    def _on_anim_finished(self) -> None:
        self._anim_running = False
        if self._expanded:
            self.body.setMaximumHeight(16777215)
        else:
            self.body.setVisible(False)
        self.updateGeometry()

    def refresh_geometry(self) -> None:
        """Re-measure the card after its content switched density."""
        self.body.updateGeometry()
        self.updateGeometry()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        radius = 16.0

        fill = QLinearGradient(0, 0, 0, h)
        fill.setColorAt(0.0, QColor(18, 31, 51, 232))
        fill.setColorAt(0.5, QColor(15, 26, 44, 226))
        fill.setColorAt(1.0, QColor(13, 23, 39, 232))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fill)
        p.drawRoundedRect(rect, radius, radius)

        # soft inner highlight along the top edge
        p.save()
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        p.setClipPath(path)
        hi = QLinearGradient(rect.left(), 0, rect.right(), 0)
        hi.setColorAt(0.0, QColor(110, 200, 255, 0))
        hi.setColorAt(0.3, QColor(110, 200, 255, 38))
        hi.setColorAt(0.7, QColor(110, 200, 255, 12))
        hi.setColorAt(1.0, QColor(110, 200, 255, 0))
        p.setPen(QPen(hi, 1.2))
        p.drawLine(QPointF(rect.left() + 12, 1.1), QPointF(rect.right() - 12, 1.1))
        p.restore()

        border = QLinearGradient(0, 0, 0, h)
        border.setColorAt(0.0, QColor(42, 72, 110, 235))
        border.setColorAt(0.5, QColor(32, 56, 88, 210))
        border.setColorAt(1.0, QColor(28, 48, 78, 210))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(border, 1.0))
        p.drawRoundedRect(rect, radius, radius)
        p.end()
