"""Central workspace: welcome screen, quick actions, conversation and composer."""

from __future__ import annotations

import math
import time

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
    QTextLayout,
    QTextOption,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ui.motion import dur, motion
from ui.painting import clamp, draw_aether_mark, qc
from ui.styles import colors
from ui.styles.theme import font
from .aether_core import AetherCore, CoreState
from .common import make_label
from .message_composer import MessageComposer


# ---------------------------------------------------------------------------
# Heading pieces
# ---------------------------------------------------------------------------


class GradientHeading(QWidget):
    """Large display heading filled with a cyan to periwinkle gradient."""

    def __init__(self, text: str, pixel_size: int = 48, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._text = text
        self._pixel_size = pixel_size
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._apply_metrics(pixel_size)

    def _apply_metrics(self, pixel_size: int) -> None:
        self._font = font(pixel_size, 700, family=None, spacing=-0.6)
        fm = QFontMetricsF(self._font)
        width = int(fm.horizontalAdvance(self._text) + 14)
        self.setFixedSize(QSize(width, int(pixel_size * 1.34)))

    def set_pixel_size(self, pixel_size: int) -> None:
        if pixel_size != self._pixel_size:
            self._pixel_size = pixel_size
            self._apply_metrics(pixel_size)
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = float(self.width()), float(self.height())
        grad = QLinearGradient(0, 0, w, 0)
        grad.setColorAt(0.0, QColor("#3FDAFF"))
        grad.setColorAt(0.38, QColor("#5FCBFF"))
        grad.setColorAt(0.74, QColor("#8FB2FF"))
        grad.setColorAt(1.0, QColor("#ACA6FF"))
        p.setFont(self._font)
        p.setPen(QPen(QBrush(grad), 1.0))
        p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self._text)
        p.end()


class AccentRule(QWidget):
    """Thin glowing rule with an angled step beneath the subtitle."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(QSize(236, 12))
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        path = QPainterPath()
        path.moveTo(2, 4.5)
        path.lineTo(148, 4.5)
        path.lineTo(162, 8.5)
        path.lineTo(230, 8.5)
        grad = QLinearGradient(2, 0, 230, 0)
        grad.setColorAt(0.0, QColor(60, 222, 255, 235))
        grad.setColorAt(0.55, QColor(60, 200, 255, 150))
        grad.setColorAt(1.0, QColor(60, 200, 255, 0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(0, 190, 255, 40), 4.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(path)
        p.setPen(QPen(QBrush(grad), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(path)
        p.end()


# ---------------------------------------------------------------------------
# Greeting card
# ---------------------------------------------------------------------------


class GreetingCard(QWidget):
    """Assistant greeting with an avatar badge and message body."""

    LINES = (
        "Hello, Wither! \u2728",
        "I'm Aether, your ever-loyal AI companion.",
        "What would you like to explore today?",
    )

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._compact = False
        self.setFixedHeight(170)
        self.setMinimumWidth(452)
        self.setMaximumWidth(560)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def set_compact(self, compact: bool) -> None:
        compact = bool(compact)
        if compact == self._compact:
            return
        self._compact = compact
        self.setFixedHeight(162 if compact else 170)
        self.setMinimumWidth(404 if compact else 452)
        self.updateGeometry()
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = float(self.width()), float(self.height())
        compact = self._compact

        # --- avatar badge
        c = QPointF(33.0 if compact else 37.0, h / 2.0 - 2.0)
        r = 27.0 if compact else 31.0
        halo = QRadialGradient(c, r * 1.75)
        halo.setColorAt(0.0, QColor(0, 200, 255, 70))
        halo.setColorAt(0.55, QColor(0, 160, 255, 28))
        halo.setColorAt(1.0, QColor(0, 160, 255, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(c, r * 1.75, r * 1.75)

        ring = QLinearGradient(c.x() - r, c.y() - r, c.x() + r, c.y() + r)
        ring.setColorAt(0.0, QColor("#66E8FF"))
        ring.setColorAt(0.55, QColor("#2ABEFF"))
        ring.setColorAt(1.0, QColor("#3B7BFF"))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(0, 190, 255, 38), 6.0 if compact else 7.0))
        p.drawEllipse(c, r - 2.2, r - 2.2)
        p.setPen(QPen(ring, 2.0 if compact else 2.2))
        p.drawEllipse(c, r - 1.4, r - 1.4)

        inner = QRadialGradient(QPointF(c.x() - 8, c.y() - 12), r * 1.4)
        inner.setColorAt(0.0, QColor("#1B355E"))
        inner.setColorAt(0.6, QColor("#0F2039"))
        inner.setColorAt(1.0, QColor("#091426"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(inner)
        p.drawEllipse(c, r - (4.8 if compact else 5.5), r - (4.8 if compact else 5.5))
        mark = 33.0 if compact else 38.0
        draw_aether_mark(p, QRectF(c.x() - mark / 2.0, c.y() - mark / 2.0, mark, mark), glow=False)

        # --- message card
        if compact:
            card = QRectF(78, 6, w - 80, h - 12)
        else:
            card = QRectF(86, 6, w - 88, h - 12)
        radius = 17.0 if compact else 18.0
        fill = QLinearGradient(card.left(), card.top(), card.right(), card.bottom())
        fill.setColorAt(0.0, QColor(19, 34, 58, 238))
        fill.setColorAt(0.55, QColor(15, 28, 48, 232))
        fill.setColorAt(1.0, QColor(13, 24, 42, 232))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fill)
        p.drawRoundedRect(card, radius, radius)

        clip = QPainterPath()
        clip.addRoundedRect(card, radius, radius)
        p.save()
        p.setClipPath(clip)
        corner = QRadialGradient(QPointF(card.left() + 26, card.top() + 8), 170)
        corner.setColorAt(0.0, QColor(0, 190, 255, 34))
        corner.setColorAt(1.0, QColor(0, 190, 255, 0))
        p.setBrush(corner)
        p.drawRect(card)
        top_hi = QLinearGradient(card.left(), 0, card.right(), 0)
        top_hi.setColorAt(0.0, QColor(110, 215, 255, 150))
        top_hi.setColorAt(0.35, QColor(110, 215, 255, 50))
        top_hi.setColorAt(1.0, QColor(110, 215, 255, 0))
        p.setPen(QPen(QBrush(top_hi), 1.2))
        p.drawLine(QPointF(card.left() + 6, card.top() + 1.0), QPointF(card.right() - 10, card.top() + 1.0))
        p.restore()

        border = QLinearGradient(card.left(), card.top(), card.right(), card.bottom())
        border.setColorAt(0.0, QColor(62, 128, 178, 235))
        border.setColorAt(0.5, QColor(43, 76, 112, 225))
        border.setColorAt(1.0, QColor(36, 62, 96, 220))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(border, 1.0))
        p.drawRoundedRect(card, radius, radius)

        # --- header
        if compact:
            x = card.left() + 18
            header_y = card.top() + 15
            name_font = font(15.0, 700)
            pill_offset, pill_top, pill_w, pill_h, pill_font = 10, 2, 64, 20, font(11, 600)
            line_font = font(15.0, 400)
            line_y = header_y + 30
            line_step = 24
            line_width = card.width() - 30
        else:
            x = card.left() + 22
            header_y = card.top() + 18
            name_font = font(15.5, 700)
            pill_offset, pill_top, pill_w, pill_h, pill_font = 12, 1, 70, 22, font(11.5, 600)
            line_font = font(15.5, 400)
            line_y = header_y + 34
            line_step = 25
            line_width = card.width() - 34
        p.setFont(name_font)
        p.setPen(QColor("#4FD9FF"))
        p.drawText(QRectF(x, header_y, 90, 24), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "Aether")
        name_w = QFontMetricsF(name_font).horizontalAdvance("Aether")

        pill = QRectF(x + name_w + pill_offset, header_y + pill_top, pill_w, pill_h)
        p.setPen(QPen(QColor(112, 144, 255, 105), 1.0))
        p.setBrush(QColor(64, 98, 205, 78))
        p.drawRoundedRect(pill, pill_h / 2.0, pill_h / 2.0)
        p.setFont(pill_font)
        p.setPen(QColor("#B4C3FF"))
        p.drawText(pill, Qt.AlignmentFlag.AlignCenter, "Assistant")

        # --- message lines
        p.setFont(line_font)
        p.setPen(QColor("#E3EEFC"))
        for index, line in enumerate(self.LINES):
            p.drawText(
                QRectF(x, line_y + index * line_step, line_width, line_step),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                line,
            )
        p.end()


# ---------------------------------------------------------------------------
# Quick actions
# ---------------------------------------------------------------------------


class QuickActionButton(QAbstractButton):
    """Pill shaped shortcut with tinted icon and hover glow."""

    def __init__(self, key: str, label: str, icon: str, accent: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.key = key
        self._label = label
        self._icon = icon
        self._accent = QColor(accent)
        self._hover = 0.0
        self._hovered = False
        self._compact = False
        self._padding = 0.0
        self._icon_size = 0.0
        self._gap = 0.0
        self._apply_metrics()
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setToolTip(f"Insert a starter prompt: {label}")

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)

    def _apply_metrics(self) -> None:
        compact = self._compact
        self._font = font(13.0 if compact else 13.5, 500)
        text_w = QFontMetricsF(self._font).horizontalAdvance(self._label)
        self._padding = 15.0 if compact else 19.0
        self._icon_size = 17.0 if compact else 18.0
        self._gap = 8.0 if compact else 9.0
        width = int(self._padding * 2 + self._icon_size + self._gap + text_w + 2)
        self.setFixedSize(QSize(width, 38 if compact else 42))

    def set_compact(self, compact: bool) -> None:
        compact = bool(compact)
        if compact == self._compact:
            return
        self._compact = compact
        self._apply_metrics()
        self.updateGeometry()
        self.update()

    def _on_anim(self, value) -> None:
        self._hover = float(value)
        self.update()

    def _animate(self, target: float) -> None:
        self._anim.stop()
        self._anim.setDuration(dur(160))
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(target)
        self._anim.start()

    def enterEvent(self, event: QEvent) -> None:  # noqa: N802
        self._hovered = True
        self._animate(1.0)

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        self._hovered = False
        self._animate(0.0)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = float(self.width()), float(self.height())
        hover = self._hover
        pressed = self.isDown()
        rect = QRectF(1.5, 1.5, w - 3.0, h - 3.0)
        radius = rect.height() / 2.0

        if hover > 0.01 or pressed:
            for spread, alpha in ((5.0, 0.06), (2.4, 0.10)):
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(qc(self._accent, alpha * hover * (1.4 if pressed else 1.0)), spread))
                p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)

        fill = QLinearGradient(0, 0, 0, h)
        top = _mix(QColor(20, 34, 56), QColor(26, 48, 78), hover)
        bottom = _mix(QColor(14, 25, 42), QColor(18, 36, 62), hover)
        if pressed:
            top, bottom = top.darker(112), bottom.darker(112)
        fill.setColorAt(0.0, top)
        fill.setColorAt(1.0, bottom)
        p.setBrush(fill)
        border_color = _mix(QColor(42, 68, 102), qc(self._accent, 0.72), hover)
        p.setPen(QPen(border_color, 1.0 + 0.2 * hover))
        p.drawRoundedRect(rect, radius, radius)

        # top hairline sheen
        hi = QLinearGradient(rect.left(), 0, rect.right(), 0)
        hi.setColorAt(0.0, QColor(140, 200, 255, 0))
        hi.setColorAt(0.4, QColor(140, 200, 255, int(26 + 26 * hover)))
        hi.setColorAt(1.0, QColor(140, 200, 255, 0))
        p.setPen(QPen(QBrush(hi), 1.1))
        p.drawLine(QPointF(rect.left() + 16, rect.top() + 1.0), QPointF(rect.right() - 16, rect.top() + 1.0))

        # icon with faint glow
        from ui.icons import paint_icon

        icon_rect = QRectF(self._padding, (h - self._icon_size) / 2.0, self._icon_size, self._icon_size)
        if hover > 0.02:
            paint_icon(p, self._icon, icon_rect.adjusted(-1.4, -1.4, 1.4, 1.4), qc(self._accent, 0.20 * hover), 3.6)
        icon_color = _mix(self._accent, QColor("#FFFFFF"), 0.22 * hover)
        paint_icon(p, self._icon, icon_rect, icon_color, 1.9)

        # label
        p.setFont(self._font)
        p.setPen(_mix(QColor("#D3E1F5"), QColor("#FFFFFF"), hover))
        text_x = self._padding + self._icon_size + self._gap
        p.drawText(QRectF(text_x, 0, w - text_x - self._padding + 4, h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self._label)
        p.end()


def _mix(a: QColor, b: QColor, t: float) -> QColor:
    t = clamp(t)
    return QColor(
        int(a.red() + (b.red() - a.red()) * t),
        int(a.green() + (b.green() - a.green()) * t),
        int(a.blue() + (b.blue() - a.blue()) * t),
        int(a.alpha() + (b.alpha() - a.alpha()) * t),
    )


QUICK_ACTIONS: list[tuple[str, str, str, str, str]] = [
    # key, label, icon, accent, starter prompt
    ("explore_tools", "Explore Tools", "sparkle", "#4FD8FF", "Explore the available tools with me."),
    ("help_code", "Help with Code", "code", "#5E9DFF", "Help me with a coding problem."),
    ("remember", "Remember This", "bulb", "#FFC15A", "Remember this for me: "),
    ("just_chat", "Just Chat", "sparkles", "#A98BFF", "Let's just chat."),
]


class QuickActionsRow(QWidget):
    """Row of four quick action pills."""

    actionTriggered = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(10)
        self.buttons: dict[str, QuickActionButton] = {}
        for key, label, icon, accent, _prompt in QUICK_ACTIONS:
            button = QuickActionButton(key, label, icon, accent)
            button.clicked.connect(lambda _checked=False, k=key: self.actionTriggered.emit(k))
            self.buttons[key] = button
            self._layout.addWidget(button)
        self._layout.addStretch(1)

    def set_compact(self, compact: bool) -> None:
        self._layout.setSpacing(8 if compact else 10)
        for button in self.buttons.values():
            button.set_compact(compact)
        self._layout.invalidate()
        self.updateGeometry()


# ---------------------------------------------------------------------------
# Welcome page
# ---------------------------------------------------------------------------


class WelcomePage(QWidget):
    """Hero heading + core visualizer + greeting card + quick actions."""

    quickActionTriggered = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._compact = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self._outer = outer
        outer.addSpacing(10)
        self._top_spacer = outer.itemAt(outer.count() - 1)

        hero = QHBoxLayout()
        hero.setContentsMargins(0, 0, 0, 0)
        hero.setSpacing(6)
        self._hero = hero

        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(0)
        self._left = left
        left.addSpacing(26)
        self._hero_top_spacer = left.itemAt(left.count() - 1)
        self.heading = GradientHeading("Good evening.", 48)
        left.addWidget(self.heading)
        left.addSpacing(2)
        self._heading_gap = left.itemAt(left.count() - 1)
        self.subtitle = make_label("What can I help you with?", font(23, 400, spacing=0.1), QColor("#BCCFE9"))
        left.addWidget(self.subtitle)
        left.addSpacing(12)
        self._rule_gap = left.itemAt(left.count() - 1)
        left.addWidget(AccentRule())
        left.addSpacing(38)
        self._greeting_gap = left.itemAt(left.count() - 1)
        self.greeting = GreetingCard()
        left.addWidget(self.greeting)
        left.addStretch(1)

        self._left_holder = QWidget()
        self._left_holder.setLayout(left)
        self._left_holder.setMinimumWidth(465)
        self._left_holder.setMaximumWidth(560)
        self._left_holder.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        hero.addWidget(self._left_holder, 11)

        self.core = AetherCore()
        self.core.setMinimumSize(QSize(280, 260))
        hero.addWidget(self.core, 10, Qt.AlignmentFlag.AlignVCenter)

        outer.addLayout(hero, 1)
        outer.addSpacing(14)
        self._quick_gap = outer.itemAt(outer.count() - 1)

        self.quick_actions = QuickActionsRow()
        self.quick_actions.actionTriggered.connect(self.quickActionTriggered)
        outer.addWidget(self.quick_actions)
        outer.addStretch(2)

    def set_compact(self, compact: bool) -> None:
        """Tighten the hero so it still fits on 1280-wide (and shorter) screens."""
        compact = bool(compact)
        if compact == self._compact:
            return
        self._compact = compact
        self.heading.set_pixel_size(42 if compact else 48)
        self.subtitle.setFont(font(21 if compact else 23, 400, spacing=0.1))
        self.greeting.set_compact(compact)
        self._left_holder.setMinimumWidth(404 if compact else 465)
        self.core.setMinimumSize(QSize(232, 222) if compact else QSize(280, 260))
        self.quick_actions.set_compact(compact)
        self._hero_top_spacer.changeSize(0, 14 if compact else 26)
        self._heading_gap.changeSize(0, 0 if compact else 2)
        self._rule_gap.changeSize(0, 9 if compact else 12)
        self._greeting_gap.changeSize(0, 22 if compact else 38)
        self._top_spacer.changeSize(0, 6 if compact else 10)
        self._quick_gap.changeSize(0, 8 if compact else 14)
        self._left.invalidate()
        self._hero.invalidate()
        self._outer.invalidate()
        self.updateGeometry()

    def starter_prompt(self, key: str) -> tuple[str, str]:
        for action_key, label, _icon, _accent, prompt in QUICK_ACTIONS:
            if action_key == key:
                return label, prompt
        return "", ""


# ---------------------------------------------------------------------------
# Conversation page (preview session, no backend)
# ---------------------------------------------------------------------------


class _Bubble(QLabel):
    """Message bubble with rounded styling."""

    def __init__(self, text: str, *, user: bool, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setWordWrap(True)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.setFont(font(14.5, 400))
        self.setMaximumWidth(620)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        if user:
            self.setStyleSheet(
                "QLabel { color: #ECF5FF; background: rgba(34, 104, 196, 0.32);"
                " border: 1px solid rgba(72, 178, 255, 0.55); border-radius: 17px;"
                " padding: 11px 16px; }"
            )
        else:
            self.setStyleSheet(
                "QLabel { color: #C6D6EE; background: rgba(0, 200, 255, 0.05);"
                " border: 1px solid rgba(78, 140, 200, 0.45); border-radius: 17px;"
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
        self.setToolTip("Placeholder state — no conversation engine is attached")

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = float(self.width()), float(self.height())
        rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        radius = 16.0

        fill = QLinearGradient(0, 0, 0, h)
        fill.setColorAt(0.0, QColor(18, 32, 54, 236))
        fill.setColorAt(1.0, QColor(13, 24, 41, 230))
        p.setPen(QPen(QColor(72, 112, 160, 140), 1.0))
        p.setBrush(fill)
        p.drawRoundedRect(rect, radius, radius)

        # Aether badge
        c = QPointF(self._pad_x + self._badge / 2.0, self._pad_y + self._badge / 2.0)
        r = self._badge / 2.0
        grad = QRadialGradient(QPointF(c.x() - 4, c.y() - 5), r * 1.7)
        grad.setColorAt(0.0, QColor("#1D3D6A"))
        grad.setColorAt(1.0, QColor("#0A1629"))
        p.setPen(QPen(QColor(0, 190, 255, 165), 1.2))
        p.setBrush(grad)
        p.drawEllipse(c, r - 1.0, r - 1.0)
        draw_aether_mark(p, QRectF(c.x() - 8.5, c.y() - 8.5, 17, 17), glow=False)

        # Message
        p.setFont(self._font)
        p.setPen(QColor("#AEC2DF"))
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
        "interface only — no AI response was generated and nothing was sent anywhere."
    )

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._message_count = 0
        self._notice_added = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addSpacing(14)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(12)

        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(2)
        title = make_label("Conversation", font(25, 700, spacing=-0.2), QColor("#DCEBFF"))
        title_col.addWidget(title)
        self.subtitle = make_label("Preview session · local interface only", font(12.5, 500), QColor(colors.TEXT_SECONDARY))
        title_col.addWidget(self.subtitle)
        title_col.addSpacing(8)
        button_row = QHBoxLayout()
        button_row.setContentsMargins(0, 0, 0, 0)
        self.new_chat_button = QPushButton("+  New chat")
        self.new_chat_button.setObjectName("ghostButton")
        self.new_chat_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.new_chat_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.new_chat_button.clicked.connect(self.newChatRequested)
        button_row.addWidget(self.new_chat_button)
        button_row.addStretch(1)
        title_col.addLayout(button_row)
        title_col.addStretch(1)
        header.addLayout(title_col, 1)

        self.core = AetherCore(compact=True)
        header.addWidget(self.core, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)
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
        self._messages.setContentsMargins(2, 10, 10, 10)
        self._messages.setSpacing(10)
        self._messages.addStretch(1)
        self.scroll.setWidget(self._container)
        outer.addWidget(self.scroll, 1)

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


# ---------------------------------------------------------------------------
# Chat workspace
# ---------------------------------------------------------------------------


class ChatWorkspace(QWidget):
    """Owns the welcome / conversation stack and the shared composer."""

    messageSubmitted = Signal(str)
    attachmentRequested = Signal()
    microphoneRequested = Signal()
    quickActionTriggered = Signal(str)
    typingStarted = Signal()
    composerFocusChanged = Signal(bool)
    newChatRequested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._in_conversation = False
        self._compact: bool | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(34, 4, 22, 14)
        layout.setSpacing(4)
        self._layout = layout

        self.stack = QStackedWidget()
        self.stack.setStyleSheet("QStackedWidget { background: transparent; }")
        self.welcome = WelcomePage()
        self.conversation = ConversationPage()
        self.stack.addWidget(self.welcome)
        self.stack.addWidget(self.conversation)
        layout.addWidget(self.stack, 1)

        self.composer = MessageComposer()
        layout.addWidget(self.composer)
        layout.addSpacing(6)

        # Wiring
        self.welcome.quickActionTriggered.connect(self._on_quick_action)
        self.welcome.core.stateChanged.connect(self._mirror_state)
        self.composer.messageSubmitted.connect(self.messageSubmitted)
        self.composer.attachmentRequested.connect(self.attachmentRequested)
        self.composer.microphoneRequested.connect(self.microphoneRequested)
        self.composer.typingStarted.connect(self.typingStarted)
        self.composer.focusChanged.connect(self.composerFocusChanged)
        self.conversation.newChatRequested.connect(self.newChatRequested)

    # ------------------------------------------------------------------ pages

    def set_compact(self, compact: bool) -> None:
        """Adapt margins and the welcome hero to narrower windows."""
        compact = bool(compact)
        if compact == self._compact:
            return
        self._compact = compact
        if compact:
            self._layout.setContentsMargins(24, 2, 12, 8)
        else:
            self._layout.setContentsMargins(34, 4, 22, 14)
        self.welcome.set_compact(compact)
        self._layout.invalidate()
        self.updateGeometry()

    def _on_quick_action(self, key: str) -> None:
        self.quickActionTriggered.emit(key)

    def _mirror_state(self, state: str) -> None:
        """Keep the compact conversation core in sync with the main core."""
        compact_state = self.conversation.core.state.value
        if compact_state != state:
            self.conversation.core.set_state(state)

    def set_core_state(self, state: CoreState | str) -> None:
        self.welcome.core.set_state(state)
        self.conversation.core.set_state(state)

    def core_state(self) -> CoreState:
        return self.welcome.core.state

    @property
    def core(self) -> AetherCore:
        return self.welcome.core

    def in_conversation(self) -> bool:
        return self._in_conversation

    def _fade_in(self, widget: QWidget) -> None:
        if not motion.enabled:
            return
        effect = QGraphicsOpacityEffect(widget)
        effect.setOpacity(0.0)
        widget.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity", widget)
        anim.setDuration(240)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        def _cleanup() -> None:
            if widget.graphicsEffect() is effect:
                widget.setGraphicsEffect(None)

        anim.finished.connect(_cleanup)
        anim.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)

    def enter_conversation(self) -> None:
        if self._in_conversation:
            return
        self._in_conversation = True
        self.stack.setCurrentWidget(self.conversation)
        self._fade_in(self.conversation)

    def enter_welcome(self) -> None:
        if not self._in_conversation:
            return
        self._in_conversation = False
        self.stack.setCurrentWidget(self.welcome)
        self._fade_in(self.welcome)

    def add_user_message(self, text: str) -> None:
        self.enter_conversation()
        self.conversation.add_user_message(text)

    def add_assistant_message(self, text: str) -> None:
        """Display a reply supplied by a future backend through ``responseReady``."""
        self.enter_conversation()
        self.conversation.add_assistant_message(text)

    def show_placeholder_notice(self) -> None:
        self.conversation.show_placeholder_notice()

    def start_new_chat(self) -> None:
        self.conversation.reset()
        self.enter_welcome()
        self.composer.focus_input()

    # ---------------------------------------------------------------- helpers

    def insert_prompt(self, text: str) -> None:
        """If a conversation is open, return to the welcome composer first."""
        self.composer.insert_text(text)

    def show_welcome(self) -> None:
        self.stack.setCurrentWidget(self.welcome)
