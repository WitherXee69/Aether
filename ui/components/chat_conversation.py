from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPen,
    QRadialGradient,
    QTextLayout,
    QTextOption,
)
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ui.greeting import DEFAULT_COMPANION_NAME
from ui.painting import draw_aether_mark
from ui.styles import colors
from ui.styles.theme import display_font, font
from .common import make_label
from .holo_core import HoloCore


class _Bubble(QLabel):
    """Message bubble in the same sakura-glass language as the cards."""

    def __init__(self, text: str, *, user: bool, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setWordWrap(True)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.setFont(font(14.5, 400))
        natural = int(QFontMetricsF(self.font()).horizontalAdvance(text) + 44)
        self.setMinimumWidth(max(96, min(620, natural)))
        self.setMaximumWidth(620)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        if user:
            self.setStyleSheet(
                "QLabel { color: #FFF1F8; background: rgba(255, 111, 174, 0.20);"
                " border: 1px solid rgba(255, 160, 205, 0.50); border-radius: 18px;"
                " padding: 11px 16px; }"
            )
        else:
            self.setStyleSheet(
                "QLabel { color: #EAD6E2; background: rgba(255, 255, 255, 0.055);"
                " border: 1px solid rgba(255, 150, 200, 0.20); border-radius: 18px;"
                " padding: 12px 16px; }"
            )


class _NoticeBubble(QWidget):
    """Muted information card shown when a backend capability is absent."""

    TEXT_WIDTH = 500

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._text = text
        self._font = font(13.0, 400)
        self._text_w = self.TEXT_WIDTH
        self._pad_x = 18
        self._pad_y = 13
        self._badge = 28
        self._gap = 12
        self._draw_flags = (
            int(Qt.TextFlag.TextWordWrap) | int(Qt.AlignmentFlag.AlignLeft) | int(Qt.AlignmentFlag.AlignTop)
        )

        fm = QFontMetricsF(self._font)
        layout = QTextLayout(text, self._font)
        option = QTextOption()
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        layout.setTextOption(option)
        layout.beginLayout()
        line_count = 0
        while True:
            line = layout.createLine()
            if not line.isValid():
                break
            line.setLineWidth(self._text_w)
            line_count += 1
        layout.endLayout()
        self._text_h = int(math.ceil(max(1, line_count) * fm.lineSpacing()))

        width = self._pad_x + self._badge + self._gap + self._text_w + self._pad_x
        height = max(self._pad_y * 2 + self._badge, self._text_h + self._pad_y * 2)
        self.setFixedSize(width, height)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setToolTip("Placeholder state \u2014 no conversation engine is attached")

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = float(self.width()), float(self.height())
        rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        radius = 18.0

        fill = QLinearGradient(0, 0, 0, h)
        fill.setColorAt(0.0, QColor(44, 20, 58, 230))
        fill.setColorAt(1.0, QColor(25, 11, 37, 232))
        p.setPen(QPen(QColor(255, 150, 200, 72), 1.0))
        p.setBrush(fill)
        p.drawRoundedRect(rect, radius, radius)

        # Aether sigil badge.
        c = QPointF(self._pad_x + self._badge / 2.0, self._pad_y + self._badge / 2.0)
        r = self._badge / 2.0
        grad = QRadialGradient(QPointF(c.x() - 4, c.y() - 5), r * 1.8)
        grad.setColorAt(0.0, QColor("#63274F"))
        grad.setColorAt(1.0, QColor("#261031"))
        p.setPen(QPen(QColor(255, 180, 215, 120), 1.1))
        p.setBrush(grad)
        p.drawEllipse(c, r - 1.0, r - 1.0)
        draw_aether_mark(p, QRectF(c.x() - 9.0, c.y() - 9.0, 18, 18), glow=False)

        # Message.
        p.setFont(self._font)
        p.setPen(QColor("#D9BCCE"))
        tx = self._pad_x + self._badge + self._gap
        p.drawText(
            QRectF(tx, self._pad_y, self._text_w, self._text_h + 4),
            self._draw_flags,
            self._text,
        )
        p.end()


class ConversationPage(QWidget):
    """Preview transcript. User messages are shown; no AI responses are generated."""

    newChatRequested = Signal()

    NOTICE_TEXT = (
        "Conversation engine not connected. This preview build records your message in the "
        "interface only \u2014 no AI response was generated and nothing was sent anywhere."
    )

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._message_count = 0
        self._notice_added = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addSpacing(26)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(12)

        self.holo = HoloCore(84)
        header.addWidget(self.holo, 0, Qt.AlignmentFlag.AlignVCenter)

        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(4)
        title_col.addStretch(1)
        title = make_label("Conversation", display_font(28, 600, spacing=-0.2), QColor("#FFF1F8"))
        title_col.addWidget(title)
        self.subtitle = make_label(
            "Preview session \u00b7 local interface only",
            font(12.5, 500),
            QColor(colors.TEXT_SECONDARY),
        )
        title_col.addWidget(self.subtitle)
        title_col.addStretch(1)
        header.addLayout(title_col, 1)

        self.new_chat_button = QPushButton("+  New chat")
        self.new_chat_button.setObjectName("ghostButton")
        self.new_chat_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.new_chat_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.new_chat_button.clicked.connect(self.newChatRequested)
        header.addWidget(self.new_chat_button, 0, Qt.AlignmentFlag.AlignVCenter)
        outer.addLayout(header)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.scroll.viewport().setStyleSheet("background: transparent;")

        self._container = QWidget()
        self._container.setStyleSheet("background: transparent;")
        self._messages = QVBoxLayout(self._container)
        self._messages.setContentsMargins(2, 18, 10, 10)
        self._messages.setSpacing(12)
        self._messages.addStretch(1)
        self.scroll.setWidget(self._container)
        outer.addWidget(self.scroll, 1)

    def set_profile(self, companion_name: str, _user_name: str = "") -> None:
        companion = " ".join(str(companion_name or "").split()) or DEFAULT_COMPANION_NAME
        self.subtitle.setText(f"Preview session with {companion} \u00b7 local interface only")

    def message_count(self) -> int:
        return self._message_count

    def add_user_message(self, text: str) -> None:
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addStretch(1)
        bubble = _Bubble(text, user=True)
        row.addWidget(bubble, 0, Qt.AlignmentFlag.AlignTop)
        holder = QWidget()
        holder.setLayout(row)
        self._messages.insertWidget(self._messages.count() - 1, holder)
        self._message_count += 1
        QTimer.singleShot(0, self._scroll_to_bottom)

    def add_assistant_message(self, text: str) -> None:
        """Append an assistant reply; used once a conversation engine is attached."""
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        bubble = _Bubble(text, user=False)
        row.addWidget(bubble, 0, Qt.AlignmentFlag.AlignTop)
        row.addStretch(1)
        holder = QWidget()
        holder.setLayout(row)
        self._messages.insertWidget(self._messages.count() - 1, holder)
        QTimer.singleShot(0, self._scroll_to_bottom)

    def show_placeholder_notice(self) -> None:
        """Explain, once per conversation, that no engine generated a reply."""
        if self._notice_added:
            return
        notice_row = QHBoxLayout()
        notice_row.setContentsMargins(0, 0, 0, 0)
        notice_row.addWidget(_NoticeBubble(self.NOTICE_TEXT))
        notice_row.addStretch(1)
        notice_holder = QWidget()
        notice_holder.setLayout(notice_row)
        self._messages.insertWidget(self._messages.count() - 1, notice_holder)
        self._notice_added = True
        QTimer.singleShot(0, self._scroll_to_bottom)

    def _scroll_to_bottom(self) -> None:
        bar = self.scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    def reset(self) -> None:
        while self._messages.count() > 1:
            item = self._messages.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._message_count = 0
        self._notice_added = False
