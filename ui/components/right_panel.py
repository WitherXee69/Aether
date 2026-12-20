"""Right information rail: utility actions and the three collapsible cards."""

from __future__ import annotations

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from ui.icons import IconButton
from ui.painting import draw_dot
from ui.styles import colors
from .connected_services import ConnectedServicesCard
from .recent_activity import RecentActivityCard
from .system_overview import SystemOverviewCard


class NotificationButton(IconButton):
    """Bell button with a small unread dot."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("bell", 36, 20, colors.TEXT_SECONDARY, "#E8F1FF", parent)
        self.setToolTip("Notifications")

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        draw_dot(p, QPointF(self.width() - 11.0, 10.0), 3.2, QColor("#FF4F6D"), glow=0.8)
        p.end()


class RightPanel(QWidget):
    """Fixed width rail that stacks the system information cards.

    The cards live inside a frameless, transparent scroll area so the rail stays
    usable when the window is short; at the target size no scrollbar appears.
    """

    activityRequested = Signal()
    notificationsRequested = Signal()
    moreRequested = Signal()
    viewAllRequested = Signal()

    WIDE_WIDTH = 300
    COMPACT_WIDTH = 268

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._compact: bool | None = None
        self.setFixedWidth(self.WIDE_WIDTH)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._utilities = QHBoxLayout()
        self._utilities.setContentsMargins(10, 8, 16, 4)
        self._utilities.setSpacing(2)
        self._utilities.addStretch(1)

        self.activity_button = IconButton("activity", 36, 20, colors.TEXT_SECONDARY, "#E8F1FF")
        self.activity_button.setToolTip("System activity (placeholder)")
        self.activity_button.clicked.connect(self.activityRequested)
        self._utilities.addWidget(self.activity_button)

        self.notify_button = NotificationButton()
        self.notify_button.clicked.connect(self.notificationsRequested)
        self._utilities.addWidget(self.notify_button)

        self.more_button = IconButton("more", 36, 20, colors.TEXT_SECONDARY, "#E8F1FF")
        self.more_button.setToolTip("More options (placeholder)")
        self.more_button.clicked.connect(self.moreRequested)
        self._utilities.addWidget(self.more_button)
        layout.addLayout(self._utilities)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        self._content = QWidget()
        self._content.setObjectName("rightPanelContent")
        self._content.setStyleSheet("#rightPanelContent { background: transparent; }")
        self._content_layout = QVBoxLayout(self._content)
        self._content_layout.setContentsMargins(10, 2, 14, 12)
        self._content_layout.setSpacing(10)

        self.system_card = SystemOverviewCard()
        self.services_card = ConnectedServicesCard()
        self.activity_card = RecentActivityCard()
        self.activity_card.viewAllRequested.connect(lambda: self.viewAllRequested.emit())

        for card in self.cards():
            self._content_layout.addWidget(card)
        self._content_layout.addStretch(1)

        self.scroll.setWidget(self._content)
        layout.addWidget(self.scroll, 1)

        self.set_compact(False)

    def cards(self) -> tuple[QWidget, QWidget, QWidget]:
        return self.system_card, self.services_card, self.activity_card

    def is_compact(self) -> bool:
        return bool(self._compact)

    def set_compact(self, compact: bool) -> None:
        """Switch between the full rail and the tighter layout for narrow windows."""
        compact = bool(compact)
        if compact == self._compact:
            return
        self._compact = compact
        if compact:
            self.setFixedWidth(self.COMPACT_WIDTH)
            self._utilities.setContentsMargins(8, 6, 14, 2)
            self._content_layout.setContentsMargins(8, 2, 12, 8)
            self._content_layout.setSpacing(8)
        else:
            self.setFixedWidth(self.WIDE_WIDTH)
            self._utilities.setContentsMargins(10, 8, 16, 4)
            self._content_layout.setContentsMargins(10, 2, 14, 12)
            self._content_layout.setSpacing(10)
        for card in self.cards():
            card.set_compact(compact)
        self._content_layout.invalidate()
        self._content.updateGeometry()
