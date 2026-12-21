from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QObject,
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
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ui.greeting import DEFAULT_COMPANION_NAME, DEFAULT_USER_NAME, companion_beat
from ui.icons import paint_icon
from ui.motion import dur, motion
from ui.painting import clamp, draw_aether_mark, qc
from ui.styles import colors
from ui.styles.theme import display_font, font
from .aether_core import CoreState
from .common import make_label
from .holo_core import HoloCore
from .message_composer import MessageComposer


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _mix(a: QColor, b: QColor, t: float) -> QColor:
    t = clamp(t)
    return QColor(
        int(a.red() + (b.red() - a.red()) * t),
        int(a.green() + (b.green() - a.green()) * t),
        int(a.blue() + (b.blue() - a.blue()) * t),
        int(a.alpha() + (b.alpha() - a.alpha()) * t),
    )


def _wrapped_lines(text: str, text_font, width: float, max_lines: int) -> list[str]:
    """Greedy word wrap with a hard line cap and ellipsis on overflow."""
    fm = QFontMetricsF(text_font)
    lines: list[str] = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if not current or fm.horizontalAdvance(candidate) <= width:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    if len(lines) <= max_lines:
        return lines
    kept = lines[:max_lines]
    overflow = " ".join(lines[max_lines - 1 :])
    kept[-1] = fm.elidedText(overflow, Qt.TextElideMode.ElideRight, width)
    return kept


# ---------------------------------------------------------------------------
# Heading
# ---------------------------------------------------------------------------


class GradientHeading(QWidget):
    """Large geometric display heading with a white-to-petal-pink sheen."""

    def __init__(self, text: str, pixel_size: int = 50, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._text = text
        self._pixel_size = pixel_size
        self._max_width = 720
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._apply_metrics(pixel_size)

    def _apply_metrics(self, pixel_size: int) -> None:
        size = int(pixel_size)
        text_font = display_font(size, 600, spacing=-0.4)
        fm = QFontMetricsF(text_font)
        while size > 26 and fm.horizontalAdvance(self._text) + 26 > self._max_width:
            size -= 1
            text_font = display_font(size, 600, spacing=-0.4)
            fm = QFontMetricsF(text_font)
        self._font = text_font
        width = min(self._max_width, int(fm.horizontalAdvance(self._text) + 26))
        self.setFixedSize(QSize(max(220, width), int(pixel_size * 1.34)))

    def set_pixel_size(self, pixel_size: int) -> None:
        if pixel_size != self._pixel_size:
            self._pixel_size = pixel_size
            self._apply_metrics(pixel_size)
            self.update()

    def set_text(self, text: str, *, max_width: int | None = None) -> None:
        if max_width is not None:
            self._max_width = int(max_width)
        if text != self._text or max_width is not None:
            self._text = text
            self._apply_metrics(self._pixel_size)
            self.update()

    def text(self) -> str:
        return self._text

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = float(self.width()), float(self.height())
        grad = QLinearGradient(0, 0, w, 0)
        grad.setColorAt(0.0, QColor("#FFFFFF"))
        grad.setColorAt(0.48, QColor("#FFE7F1"))
        grad.setColorAt(1.0, QColor("#FFA8D0"))
        p.setFont(self._font)
        p.setPen(QPen(QBrush(grad), 1.0))
        label = QFontMetricsF(self._font).elidedText(self._text, Qt.TextElideMode.ElideRight, w - 2.0)
        p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, label)
        p.end()


class GreetingBeat(QWidget):
    """Quiet time-of-day status line shown under the welcome hero."""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._text = text or companion_beat(DEFAULT_COMPANION_NAME, DEFAULT_USER_NAME)
        self._compact = False
        self._font = font(11.8, 500)
        self.setFixedHeight(20)
        self.setFixedWidth(520)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def text(self) -> str:
        return self._text

    def set_text(self, text: str) -> None:
        text = text or ""
        if text != self._text:
            self._text = text
            self.update()

    def set_compact(self, compact: bool) -> None:
        compact = bool(compact)
        if compact == self._compact:
            return
        self._compact = compact
        self._font = font(11.2 if compact else 11.8, 500)
        self.setFixedWidth(500 if compact else 520)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = float(self.width()), float(self.height())
        cy = h / 2.0

        glow = QRadialGradient(QPointF(7.0, cy), 9.0)
        glow.setColorAt(0.0, QColor(95, 231, 224, 112))
        glow.setColorAt(1.0, QColor(95, 231, 224, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QPointF(7.0, cy), 9.0, 9.0)
        p.setBrush(QColor("#8FF7F1"))
        p.drawEllipse(QPointF(7.0, cy), 2.4, 2.4)

        fm = QFontMetricsF(self._font)
        label = fm.elidedText(self._text, Qt.TextElideMode.ElideRight, max(20.0, w - 22.0))
        p.setFont(self._font)
        p.setPen(QColor("#FFC4DE"))
        p.drawText(
            QRectF(19.0, 0.0, w - 19.0, h),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            label,
        )
        p.end()


# ---------------------------------------------------------------------------
# Suggestion cards
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Suggestion:
    key: str
    title: str
    icon: str
    accent: str
    description: str
    basis: str
    prompt: str


SUGGESTIONS: tuple[Suggestion, ...] = (
    Suggestion(
        key="daily_recap",
        title="Daily Recap",
        icon="sun",
        accent=colors.SAKURA,
        description="Meetings, replies, and focus blocks wrapped up in one quick summary.",
        basis="Example \u00b7 daily wrap-up",
        prompt="Give me a recap of my day.",
    ),
    Suggestion(
        key="weekly_draft",
        title="Weekly Update Draft",
        icon="refresh",
        accent=colors.CYBER,
        description="Turn your raw notes into a polished Monday update you can review.",
        basis="Example \u00b7 writing helper",
        prompt="Draft my weekly update from my notes.",
    ),
    Suggestion(
        key="quick_reminder",
        title="Quick Reminder",
        icon="chat",
        accent=colors.VIOLET,
        description="Jot a nudge for later, like calling Sarah on Friday afternoon.",
        basis="Example \u00b7 reminders",
        prompt="Remind me to call Sarah on Friday.",
    ),
    Suggestion(
        key="focus_time",
        title="Focus Time",
        icon="sparkles",
        accent=colors.AMBER,
        description="Protect a distraction-free block when you\u2019re at your sharpest.",
        basis="Example \u00b7 scheduling",
        prompt="Block 10 AM tomorrow for focus time.",
    ),
)


class SuggestionCard(QAbstractButton):
    """Wide glass suggestion card: icon tile on the left, copy on the right."""

    HEIGHT = 146
    COMPACT_HEIGHT = 136

    def __init__(self, suggestion: Suggestion, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.suggestion = suggestion
        self._accent = QColor(suggestion.accent)
        self.setFixedHeight(self.HEIGHT)
        self.setMinimumWidth(300)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setToolTip(f"Insert prompt: {suggestion.prompt}")
        self.setAccessibleName(suggestion.title)
        self._hover = 0.0
        self._compact = False

        self._title_font = font(15.5, 600)
        self._desc_font = font(12.3, 400)
        self._basis_font = font(10.8, 500)

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(170)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_hover_value)

    def _on_hover_value(self, value) -> None:
        self._hover = float(value)
        self.update()

    def _animate(self, target: float) -> None:
        self._anim.stop()
        self._anim.setDuration(dur(170))
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(target)
        self._anim.start()

    def enterEvent(self, event: QEvent) -> None:  # noqa: N802
        self._animate(1.0)

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        self._animate(0.0)

    def set_compact(self, compact: bool) -> None:
        compact = bool(compact)
        if compact == self._compact:
            return
        self._compact = compact
        self._title_font = font(14.5 if compact else 15.5, 600)
        self._desc_font = font(11.9 if compact else 12.3, 400)
        self.setFixedHeight(self.COMPACT_HEIGHT if compact else self.HEIGHT)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = float(self.width()), float(self.height())
        hover = self._hover
        pressed = self.isDown()
        accent = self._accent
        lift = 2.0 * hover

        p.translate(0.0, -lift)
        rect = QRectF(0.5, 1.5 + lift, w - 1.0, h - 4.0)
        radius = 20.0

        # Soft sakura lift glow.
        if hover > 0.01:
            for width, alpha, grow in ((10.0, 0.055, 2.5), (5.5, 0.09, 1.0)):
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(qc("#FF7FBC", alpha * hover), width))
                p.drawRoundedRect(rect.adjusted(-grow, -grow, grow, grow), radius + grow, radius + grow)

        top = _mix(QColor(46, 22, 60, 224), QColor(62, 30, 78, 236), hover)
        mid = _mix(QColor(35, 16, 47, 218), QColor(47, 22, 62, 228), hover)
        bottom = _mix(QColor(26, 11, 37, 226), QColor(36, 16, 50, 234), hover)
        if pressed:
            top, mid, bottom = top.darker(110), mid.darker(110), bottom.darker(110)

        fill = QLinearGradient(rect.left(), rect.top(), rect.right(), rect.bottom())
        fill.setColorAt(0.0, top)
        fill.setColorAt(0.48, mid)
        fill.setColorAt(1.0, bottom)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fill)
        p.drawRoundedRect(rect, radius, radius)

        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(rect, radius, radius)
        p.setClipPath(clip)

        # Coloured wash spilling in behind the icon tile.
        corner = QRadialGradient(QPointF(rect.left() + 40.0, rect.top() + 40.0), rect.width() * 0.55)
        corner.setColorAt(0.0, QColor(accent.red(), accent.green(), accent.blue(), int(40 + 22 * hover)))
        corner.setColorAt(0.5, QColor(accent.red(), accent.green(), accent.blue(), int(10 + 8 * hover)))
        corner.setColorAt(1.0, QColor(accent.red(), accent.green(), accent.blue(), 0))
        p.setBrush(corner)
        p.drawRect(rect)

        if hover > 0.01:
            wash = QLinearGradient(rect.topLeft(), rect.bottomRight())
            wash.setColorAt(0.0, QColor(255, 170, 210, int(18 * hover)))
            wash.setColorAt(1.0, QColor(95, 231, 224, int(8 * hover)))
            p.setBrush(wash)
            p.drawRect(rect)
        p.restore()

        border = QLinearGradient(rect.topLeft(), rect.bottomRight())
        border.setColorAt(0.0, _mix(QColor(255, 190, 224, 88), QColor(255, 206, 232, 162), hover))
        border.setColorAt(0.5, _mix(QColor(170, 110, 190, 46), QColor(200, 140, 215, 96), hover))
        border.setColorAt(1.0, _mix(QColor(95, 200, 200, 34), QColor(120, 230, 224, 92), hover))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(border, 1.0 + 0.15 * hover))
        p.drawRoundedRect(rect, radius, radius)

        # --- icon tile
        tile = QRectF(18.0, 18.0, 44.0, 44.0)
        tile_top = _mix(
            QColor(accent.red(), accent.green(), accent.blue(), 88),
            QColor(
                min(255, accent.red() + 28),
                min(255, accent.green() + 28),
                min(255, accent.blue() + 28),
                128,
            ),
            hover,
        )
        tile_fill = QLinearGradient(tile.topLeft(), tile.bottomRight())
        tile_fill.setColorAt(0.0, tile_top)
        tile_fill.setColorAt(1.0, QColor(34, 15, 46, 205))
        tile_border = _mix(
            QColor(accent.red(), accent.green(), accent.blue(), 112),
            QColor(
                min(255, accent.red() + 40),
                min(255, accent.green() + 40),
                min(255, accent.blue() + 40),
                198,
            ),
            hover,
        )
        p.setPen(QPen(tile_border, 1.0))
        p.setBrush(tile_fill)
        p.drawRoundedRect(tile, 13.0, 13.0)

        icon_size = 20.0
        icon_color = _mix(accent.lighter(168), QColor("#FFFFFF"), hover * 0.65)
        paint_icon(
            p,
            self.suggestion.icon,
            QRectF(tile.center().x() - icon_size / 2, tile.center().y() - icon_size / 2, icon_size, icon_size),
            icon_color,
            1.8,
        )

        # --- text column
        text_x = 77.0
        text_w = w - text_x - 20.0

        title_font = self._title_font
        title_fm = QFontMetricsF(title_font)
        title = title_fm.elidedText(self.suggestion.title, Qt.TextElideMode.ElideRight, text_w)
        p.setFont(title_font)
        p.setPen(QColor("#FFF2F8"))
        p.drawText(
            QRectF(text_x, 17.0, text_w, 24.0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            title,
        )

        desc_font = self._desc_font
        line_height = 17.8 if self._compact else 18.4
        lines = _wrapped_lines(self.suggestion.description, desc_font, text_w, 3)
        p.setFont(desc_font)
        p.setPen(_mix(QColor("#D6B7CC"), QColor("#F4DDE9"), hover))
        y = 45.0
        for line in lines:
            p.drawText(
                QRectF(text_x, y, text_w, line_height),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                line,
            )
            y += line_height

        # --- footer: hairline, sparkle and basis text
        rule_y = h - (39.0 if self._compact else 41.0) - lift
        p.setPen(QPen(QColor(255, 175, 216, int(20 + 16 * hover)), 1.0))
        p.drawLine(
            QPointF(rect.left() + text_x, rule_y),
            QPointF(rect.right() - 20.0, rule_y),
        )

        footer_top = rule_y + 5.0
        spark_size = 12.0
        spark_color = _mix(QColor("#FF9AC7"), QColor("#FFE4F2"), hover)
        paint_icon(
            p,
            "sparkles",
            QRectF(text_x, footer_top + (h - 20.0 - footer_top) / 2, spark_size, spark_size),
            spark_color,
            1.7,
        )
        basis_font = self._basis_font
        fm = QFontMetricsF(basis_font)
        basis_x = text_x + 18.0
        basis = fm.elidedText(self.suggestion.basis, Qt.TextElideMode.ElideRight, rect.right() - 20.0 - basis_x)
        p.setFont(basis_font)
        p.setPen(_mix(QColor("#BC96B4"), QColor("#FFD5E8"), hover))
        p.drawText(
            QRectF(basis_x, footer_top, rect.right() - 20.0 - basis_x, 20.0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            basis,
        )
        p.end()


# ---------------------------------------------------------------------------
# Welcome page
# ---------------------------------------------------------------------------


class WelcomePage(QWidget):
    """Greeting hero, holographic core and a 2x2 grid of wide suggestion cards."""

    suggestionTriggered = Signal(str)

    SUBTITLE = (
        "A local-first assistant that learns how you write, plan, and focus \u2014 "
        "so you never have to repeat yourself."
    )
    MAX_WIDTH = 1040
    HOLO_SIZE = 196
    COMPACT_HOLO_SIZE = 176

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._compact = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self._outer = outer

        outer.addSpacing(30)
        self._top_spacer = outer.itemAt(outer.count() - 1)

        hero = QHBoxLayout()
        hero.setContentsMargins(2, 0, 10, 0)
        hero.setSpacing(16)
        self._hero = hero

        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(0)
        self._left = left

        self.eyebrow = QLabel("CYBER SAKURA  \u00b7  PREVIEW BUILD")
        self.eyebrow.setFont(font(10.0, 700, spacing=1.7))
        self.eyebrow.setStyleSheet(
            "QLabel { color: #A9F5F0; background: rgba(95, 231, 224, 0.08);"
            " border: 1px solid rgba(95, 231, 224, 0.32); border-radius: 11px;"
            " padding: 4px 12px; }"
        )
        self.eyebrow.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.eyebrow.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        left.addWidget(self.eyebrow, 0, Qt.AlignmentFlag.AlignLeft)
        left.addSpacing(10)
        self._eyebrow_gap = left.itemAt(left.count() - 1)

        self.heading = GradientHeading("Hey Wither, I\u2019m Aether", 50)
        left.addWidget(self.heading)
        left.addSpacing(6)
        self._subtitle_gap = left.itemAt(left.count() - 1)

        self.subtitle = QLabel(self.SUBTITLE)
        self.subtitle.setFont(font(13.2, 400))
        self.subtitle.setStyleSheet("color: #DABDD0; background: transparent;")
        self.subtitle.setWordWrap(True)
        self.subtitle.setFixedWidth(520)
        self.subtitle.setFixedHeight(44)
        self.subtitle.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.subtitle.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        left.addWidget(self.subtitle, 0, Qt.AlignmentFlag.AlignLeft)
        left.addSpacing(6)
        self._beat_gap = left.itemAt(left.count() - 1)

        self.beat = GreetingBeat()
        left.addWidget(self.beat, 0, Qt.AlignmentFlag.AlignLeft)
        left.addStretch(1)
        hero.addLayout(left, 1)

        self.holo = HoloCore(self.HOLO_SIZE)
        hero.addWidget(self.holo, 0, Qt.AlignmentFlag.AlignVCenter)
        outer.addLayout(hero)

        outer.addStretch(2)
        self._upper_stretch = outer.itemAt(outer.count() - 1)

        self.cards: dict[str, SuggestionCard] = {}
        self.cards_list: list[SuggestionCard] = []
        self._cards_layout = QGridLayout()
        self._cards_layout.setContentsMargins(0, 0, 0, 0)
        self._cards_layout.setHorizontalSpacing(16)
        self._cards_layout.setVerticalSpacing(16)
        for index, suggestion in enumerate(SUGGESTIONS):
            card = SuggestionCard(suggestion)
            card.clicked.connect(lambda _checked=False, k=suggestion.key: self.suggestionTriggered.emit(k))
            self.cards[suggestion.key] = card
            self.cards_list.append(card)
            self._cards_layout.addWidget(card, index // 2, index % 2)
        self._cards_layout.setColumnStretch(0, 1)
        self._cards_layout.setColumnStretch(1, 1)
        outer.addLayout(self._cards_layout)

        outer.addStretch(3)
        self._lower_stretch = outer.itemAt(outer.count() - 1)

    def set_compact(self, compact: bool) -> None:
        compact = bool(compact)
        if compact == self._compact:
            return
        self._compact = compact
        self.heading.set_pixel_size(41 if compact else 50)
        self.subtitle.setFont(font(12.7 if compact else 13.2, 400))
        self.subtitle.setFixedWidth(500 if compact else 520)
        self.subtitle.setFixedHeight(40 if compact else 44)
        self._top_spacer.changeSize(0, 16 if compact else 30)
        self._eyebrow_gap.changeSize(0, 7 if compact else 10)
        self._subtitle_gap.changeSize(0, 4 if compact else 6)
        self._beat_gap.changeSize(0, 4 if compact else 6)
        self._upper_stretch.changeSize(0, 1 if compact else 2)
        self._lower_stretch.changeSize(0, 2 if compact else 3)
        self._cards_layout.setHorizontalSpacing(12 if compact else 16)
        self._cards_layout.setVerticalSpacing(12 if compact else 16)
        self.holo.set_core_size(self.COMPACT_HOLO_SIZE if compact else self.HOLO_SIZE)
        self.beat.set_compact(compact)
        self.heading.set_text(self.heading.text(), max_width=560 if compact else 640)
        for card in self.cards_list:
            card.set_compact(compact)
        self._left.invalidate()
        self._hero.invalidate()
        self._outer.invalidate()
        self.updateGeometry()

    def set_profile(self, companion_name: str, user_name: str) -> None:
        companion = " ".join(str(companion_name or "").split()) or DEFAULT_COMPANION_NAME
        user = " ".join(str(user_name or "").split()) or DEFAULT_USER_NAME
        self.heading.set_text(
            f"Hey {user}, I\u2019m {companion}",
            max_width=560 if self._compact else 640,
        )
        self.beat.set_text(companion_beat(companion, user))
        self.holo.set_companion_name(companion)
        self._left.invalidate()
        self._hero.invalidate()
        self._outer.invalidate()
        self.updateGeometry()

    def starter_prompt(self, key: str) -> tuple[str, str]:
        for suggestion in SUGGESTIONS:
            if suggestion.key == key:
                return suggestion.title, suggestion.prompt
        return "", ""


# ---------------------------------------------------------------------------
# Conversation page (preview session, no backend)
# ---------------------------------------------------------------------------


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


# ---------------------------------------------------------------------------
# Chat workspace
# ---------------------------------------------------------------------------


class _CoreStateRelay(QObject):
    """Tiny state holder kept for callers that listen to ``workspace.core``."""

    stateChanged = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.state = CoreState.IDLE

    def set_state(self, state: CoreState | str) -> None:
        try:
            resolved = state if isinstance(state, CoreState) else CoreState(str(state).lower())
        except ValueError:
            raise ValueError(f"Unknown Aether Core state: {state!r}") from None
        self.state = resolved
        self.stateChanged.emit(resolved.value)


class ChatWorkspace(QWidget):
    """Owns the welcome / conversation stack and the shared composer."""

    messageSubmitted = Signal(str)
    attachmentRequested = Signal()
    foldersRequested = Signal()
    microphoneRequested = Signal()
    modelSelectorRequested = Signal()
    quickActionTriggered = Signal(str)
    typingStarted = Signal()
    composerFocusChanged = Signal(bool)
    newChatRequested = Signal()
    webSearchToggled = Signal(bool)
    researchToggled = Signal(bool)
    connectAppRequested = Signal()

    MAX_CONTENT_WIDTH = 1040
    COMPOSER_WIDTH = 850

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._in_conversation = False
        self._compact: bool | None = None
        self.core = _CoreStateRelay(self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 0, 32, 26)
        layout.setSpacing(0)
        self._layout = layout

        self.stack = QStackedWidget()
        self.stack.setStyleSheet("QStackedWidget { background: transparent; }")
        self.welcome = WelcomePage()
        self.conversation = ConversationPage()
        self.stack.addWidget(self.welcome)
        self.stack.addWidget(self.conversation)
        layout.addWidget(self.stack, 1)
        layout.addSpacing(10)
        self._composer_gap = layout.itemAt(layout.count() - 1)

        self.composer = MessageComposer()
        # Compatibility alias: the composer's toolbar replaces the old chip row.
        self.chips = self.composer.toolbar
        layout.addWidget(self.composer, 0, Qt.AlignmentFlag.AlignHCenter)

        # Wiring
        self.core.stateChanged.connect(self._apply_core_state)
        self.welcome.suggestionTriggered.connect(self._on_quick_action)
        self.composer.messageSubmitted.connect(self.messageSubmitted)
        self.composer.attachmentRequested.connect(self.attachmentRequested)
        self.composer.foldersRequested.connect(self.foldersRequested)
        self.composer.webSearchToggled.connect(self.webSearchToggled)
        self.composer.researchToggled.connect(self.researchToggled)
        self.composer.connectAppRequested.connect(self.connectAppRequested)
        self.composer.modelSelectorRequested.connect(self.modelSelectorRequested)
        self.composer.microphoneRequested.connect(self.microphoneRequested)
        self.composer.typingStarted.connect(self.typingStarted)
        self.composer.typingPulsed.connect(self._on_typing_pulse)
        self.composer.focusChanged.connect(self.composerFocusChanged)
        self.conversation.newChatRequested.connect(self.newChatRequested)

    # ------------------------------------------------------------------ layout

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._relayout()

    def _relayout(self) -> None:
        width = max(1, self.width())
        side = max(20 if self._compact else 28, (width - self.MAX_CONTENT_WIDTH) // 2)
        self._layout.setContentsMargins(side, 0, side, 16 if self._compact else 26)
        composer_width = min(self.COMPOSER_WIDTH, max(360, width - 2 * side))
        self.composer.setFixedWidth(composer_width)
        self._layout.invalidate()

    def set_compact(self, compact: bool) -> None:
        """Adapt margins, typography and cards to narrower windows."""
        compact = bool(compact)
        if compact == self._compact:
            return
        self._compact = compact
        self.welcome.set_compact(compact)
        self._relayout()
        self.updateGeometry()

    def set_profile(self, companion_name: str, user_name: str) -> None:
        """Apply the companion and user names to greetings and captions."""
        self.welcome.set_profile(companion_name, user_name)
        self.conversation.holo.set_companion_name(companion_name)
        self.conversation.set_profile(companion_name, user_name)
        self.composer.set_companion_name(companion_name)

    # ------------------------------------------------------------------ pages

    def _on_quick_action(self, key: str) -> None:
        self.quickActionTriggered.emit(key)

    def set_core_state(self, state: CoreState | str) -> None:
        self.core.set_state(state)

    def core_state(self) -> CoreState:
        return self.core.state

    def _apply_core_state(self, state: str) -> None:
        self.welcome.holo.set_state(state)
        self.conversation.holo.set_state(state)

    def active_holo(self) -> HoloCore:
        return self.conversation.holo if self._in_conversation else self.welcome.holo

    def _on_typing_pulse(self) -> None:
        self.active_holo().pulse(0.55)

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
        self.conversation.holo.pulse(0.9)
        self.conversation.add_assistant_message(text)

    def show_placeholder_notice(self) -> None:
        self.conversation.show_placeholder_notice()

    def start_new_chat(self) -> None:
        self.conversation.reset()
        self.enter_welcome()
        self.composer.focus_input()

    # ---------------------------------------------------------------- helpers

    def insert_prompt(self, text: str) -> None:
        """Replace the draft with a starter prompt and focus the input."""
        self.composer.insert_text(text)

    def show_welcome(self) -> None:
        self.stack.setCurrentWidget(self.welcome)
