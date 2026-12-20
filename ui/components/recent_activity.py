"""Recent Activity card: compact timeline of sample events."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from ui.painting import draw_dot, qc
from ui.styles import colors
from ui.styles.theme import font
from .card import CardHeader, CollapsibleCard
from .common import footnote

# Sample timeline entries: title, detail, timestamp, accent colour.
DEMO_ACTIVITY: list[tuple[str, str, str, str]] = [
    ("System Monitor", "Data collected successfully", "2m ago", colors.CYAN),
    ("Memory Updated", "Project: Withering Studios", "5m ago", colors.VIOLET),
    ("Chat Session Started", "New conversation", "6m ago", colors.GREEN),
]


class TimelineItem(QWidget):
    """One timeline row with a glowing node, connector and right-aligned time."""

    def __init__(
        self,
        title: str,
        detail: str,
        timestamp: str,
        accent: str,
        *,
        last: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._title = title
        self._detail = detail
        self._timestamp = timestamp
        self._accent = QColor(accent)
        self._last = last
        self._compact = False
        self.setFixedHeight(52)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def set_compact(self, compact: bool) -> None:
        compact = bool(compact)
        if compact == self._compact:
            return
        self._compact = compact
        self.setFixedHeight(44 if compact else 52)
        self.updateGeometry()
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        compact = self._compact

        node_x = 8.5 if compact else 9.0
        node_y = 11.5 if compact else 15.0
        text_left = 25.0 if compact else 28.0

        # Connector line to the next node.
        if not self._last:
            grad = QLinearGradient(0, node_y + 8, 0, h - 2)
            grad.setColorAt(0.0, qc(self._accent, 0.55))
            grad.setColorAt(1.0, qc(self._accent, 0.08))
            p.setPen(QPen(grad, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(node_x, node_y + 8), QPointF(node_x, h - 2))

        draw_dot(p, QPointF(node_x, node_y), 3.6 if compact else 4.0, self._accent, glow=0.75)

        if compact:
            p.setFont(font(12.6, 600))
            p.setPen(QColor("#DDE9FA"))
            p.drawText(
                QRectF(text_left, 0, w - text_left - 46, 18),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                self._title,
            )
            p.setFont(font(10.8, 400))
            p.setPen(QColor(colors.TEXT_SECONDARY))
            p.drawText(
                QRectF(text_left, 16, w - text_left, 17),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                self._detail,
            )
            p.setFont(font(9.5, 500))
            p.setPen(qc(colors.TEXT_MUTED, 0.95))
            p.drawText(
                QRectF(w - 48, 1, 46, 16),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                self._timestamp,
            )
        else:
            p.setFont(font(13.2, 600))
            p.setPen(QColor("#DDE9FA"))
            p.drawText(
                QRectF(text_left, 2, w - text_left - 54, 20),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                self._title,
            )
            p.setFont(font(11.5, 400))
            p.setPen(QColor(colors.TEXT_SECONDARY))
            p.drawText(
                QRectF(text_left, 21, w - text_left + 24, 18),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                self._detail,
            )
            p.setFont(font(10.5, 500))
            p.setPen(qc(colors.TEXT_MUTED, 0.95))
            p.drawText(
                QRectF(w - 56, 3, 54, 18),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                self._timestamp,
            )
        p.end()


class RecentActivityCard(CollapsibleCard):
    """Timeline card with a 'View All' action."""

    viewAllRequested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        header = CardHeader("Recent Activity", icon="clock", icon_color=colors.CYAN)

        self.view_all_button = QPushButton("View All →")
        self.view_all_button.setObjectName("linkButton")
        self.view_all_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.view_all_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.view_all_button.setToolTip("Open the full activity log (not available in this preview)")
        self.view_all_button.clicked.connect(lambda _checked=False: self.viewAllRequested.emit())
        header.add_extra(self.view_all_button, gap=8)

        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(12, 2, 14, 8)
        layout.setSpacing(0)
        self._body_layout = layout

        self._items: list[TimelineItem] = []
        for index, (title, detail, timestamp, accent) in enumerate(DEMO_ACTIVITY):
            item = TimelineItem(title, detail, timestamp, accent, last=index == len(DEMO_ACTIVITY) - 1)
            self._items.append(item)
            layout.addWidget(item)

        note_row = QHBoxLayout()
        note_row.setContentsMargins(16, 2, 4, 0)
        self._note = footnote("Sample activity")
        note_row.addWidget(self._note)
        note_row.addStretch(1)
        layout.addLayout(note_row)

        super().__init__(header, body, parent)

    def set_compact(self, compact: bool) -> None:
        compact = bool(compact)
        self.header.set_compact(compact)
        for item in self._items:
            item.set_compact(compact)
        if compact:
            self._body_layout.setContentsMargins(9, 0, 10, 6)
            self.view_all_button.setStyleSheet("font-size: 11px;")
            self._note.setFont(font(9.5, 500, spacing=0.1))
        else:
            self._body_layout.setContentsMargins(12, 2, 14, 8)
            self.view_all_button.setStyleSheet("")
            self._note.setFont(font(10.5, 500, spacing=0.2))
        self.refresh_geometry()
