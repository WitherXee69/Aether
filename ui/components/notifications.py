from __future__ import annotations

import math

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QPointF,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QGraphicsOpacityEffect, QWidget

from ui.icons import paint_icon
from ui.motion import dur
from ui.painting import qc
from ui.styles import colors
from ui.styles.theme import font

_LEVEL_ALIASES: dict[str, str] = {
    "error": "error",
    "err": "error",
    "critical": "error",
    "fatal": "error",
    "fail": "error",
    "failed": "error",
    "failure": "error",
    "warning": "warning",
    "warn": "warning",
    "success": "success",
    "ok": "success",
    "done": "success",
    "info": "info",
    "notice": "info",
    "notification": "info",
    "message": "info",
}

_LEVEL_STYLES: dict[str, tuple[str, str, str, int]] = {
    "info": ("NOTICE", colors.CYBER, "bell", 4400),
    "success": ("DONE", colors.GREEN, "check", 3800),
    "warning": ("WARNING", colors.AMBER, "info", 5600),
    "error": ("ERROR", colors.RED, "x", 7200),
}


def normalize_notification_level(level: object) -> str:
    """Map backend/message level strings to one of info, success, warning, error."""
    return _LEVEL_ALIASES.get(str(level or "").strip().lower(), "info")


class NoticeCard(QWidget):
    """One translucent notification card in the bottom-left notice stack."""

    dismissed = Signal(object)

    MIN_WIDTH = 248
    MAX_WIDTH = 420
    H_PAD = 16
    V_PAD = 12
    ICON_SIZE = 28
    ICON_TEXT_GAP = 12
    MAX_LINES = 4
    RADIUS = 16.0

    def __init__(self, level: str, message: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.level = normalize_notification_level(level)
        self._title, accent, self._icon, self._timeout_ms = _LEVEL_STYLES[self.level]
        self._accent = QColor(accent)
        self.message = " ".join(str(message or "").split())
        self._display_text = self.message
        self._body_height = 0.0
        self._title_font = font(9.2, 700, spacing=1.4)
        self._body_font = font(12.4, 500)
        self._title_metrics = QFontMetricsF(self._title_font)
        self._body_metrics = QFontMetricsF(self._body_font)
        self._dismissed = False
        self._fading_out = False
        self._emitted = False

        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Click to dismiss")
        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(0.0)
        self.setGraphicsEffect(self._effect)

        self._fade = QVariantAnimation(self)
        self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade.valueChanged.connect(self._on_fade)
        self._fade.finished.connect(self._on_fade_finished)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.dismiss)

    @property
    def is_dismissed(self) -> bool:
        return self._dismissed

    def _text_width(self, width: int) -> float:
        return max(40.0, float(width) - self.H_PAD - self.ICON_SIZE - self.ICON_TEXT_GAP - self.H_PAD)

    def preferred_width(self, max_width: int) -> int:
        upper = max(180, min(self.MAX_WIDTH, int(max_width)))
        lower = min(self.MIN_WIDTH, upper)
        text_w = max(
            self._title_metrics.horizontalAdvance(self._title),
            self._body_metrics.horizontalAdvance(self.message),
        )
        desired = int(self.H_PAD + self.ICON_SIZE + self.ICON_TEXT_GAP + text_w + self.H_PAD + 2)
        return max(lower, min(upper, desired))

    def measure_size(self, width: int) -> QSize:
        text_w = self._text_width(width)
        title_h = self._title_metrics.height()
        flags = Qt.TextFlag.TextWordWrap
        bounds = QRectF(0.0, 0.0, text_w, 4000.0)
        line_h = self._body_metrics.lineSpacing()
        max_body_h = line_h * self.MAX_LINES

        text = self.message
        body_rect = self._body_metrics.boundingRect(bounds, flags, text)
        if body_rect.height() > max_body_h:
            lo, hi = 0, len(text)
            best = "\u2026"
            while lo <= hi:
                mid = (lo + hi) // 2
                candidate = text[:mid].rstrip() + "\u2026"
                if self._body_metrics.boundingRect(bounds, flags, candidate).height() <= max_body_h:
                    best = candidate
                    lo = mid + 1
                else:
                    hi = mid - 1
            text = best
            body_rect = self._body_metrics.boundingRect(bounds, flags, text)

        self._display_text = text
        self._body_height = min(max_body_h, max(line_h, body_rect.height()))
        content_h = title_h + 3.0 + self._body_height
        height = int(math.ceil(max(content_h + self.V_PAD * 2, self.ICON_SIZE + self.V_PAD * 2)))
        return QSize(int(width), height)

    def start(self) -> None:
        self.show()
        self.raise_()
        self._timer.start(self._timeout_ms)
        ms = dur(220)
        if ms <= 0:
            self._effect.setOpacity(1.0)
            return
        self._fade.stop()
        self._fading_out = False
        self._fade.setDuration(ms)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.start()

    def reset_timer(self) -> None:
        if not self._dismissed:
            self._timer.start(self._timeout_ms)

    def dismiss(self) -> None:
        if self._dismissed:
            return
        self._dismissed = True
        self._timer.stop()
        self._fading_out = True
        ms = dur(200)
        if ms <= 0:
            self._effect.setOpacity(0.0)
            self._emit_dismissed()
            return
        self._fade.stop()
        self._fade.setDuration(ms)
        self._fade.setStartValue(self._effect.opacity())
        self._fade.setEndValue(0.0)
        self._fade.start()

    def _on_fade(self, value) -> None:
        self._effect.setOpacity(float(value))

    def _on_fade_finished(self) -> None:
        if self._fading_out:
            self._emit_dismissed()

    def _emit_dismissed(self) -> None:
        if self._emitted:
            return
        self._emitted = True
        self.dismissed.emit(self)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.dismiss()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = float(self.width()), float(self.height())
        rect = QRectF(1.0, 1.0, w - 2.0, h - 2.0)
        path = QPainterPath()
        path.addRoundedRect(rect, self.RADIUS, self.RADIUS)

        fill = QLinearGradient(0.0, 0.0, 0.0, h)
        fill.setColorAt(0.0, QColor(38, 17, 52, 232))
        fill.setColorAt(1.0, QColor(19, 7, 29, 226))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fill)
        p.drawPath(path)

        p.save()
        p.setClipPath(path)
        wash = QLinearGradient(rect.left(), 0.0, rect.left() + 120.0, 0.0)
        wash.setColorAt(0.0, qc(self._accent, 0.18))
        wash.setColorAt(1.0, qc(self._accent, 0.0))
        p.fillRect(rect, wash)
        p.restore()

        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(qc(self._accent, 0.50), 1.0))
        p.drawPath(path)

        title_h = self._title_metrics.height()
        content_h = title_h + 3.0 + self._body_height
        top = (h - content_h) / 2.0

        icon_left = float(self.H_PAD)
        icon_top = (h - self.ICON_SIZE) / 2.0
        badge = QRectF(icon_left, icon_top, self.ICON_SIZE, self.ICON_SIZE)
        p.setPen(QPen(qc(self._accent, 0.42), 1.0))
        p.setBrush(qc(self._accent, 0.16))
        p.drawEllipse(badge)
        inset = 6.5
        paint_icon(
            p,
            self._icon,
            badge.adjusted(inset, inset, -inset, -inset),
            self._accent,
            1.9,
        )

        text_left = icon_left + self.ICON_SIZE + self.ICON_TEXT_GAP
        text_w = self._text_width(self.width())
        p.setFont(self._title_font)
        p.setPen(qc(self._accent, 0.96))
        p.drawText(
            QRectF(text_left, top, text_w, title_h + 1.0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._title,
        )

        p.setFont(self._body_font)
        p.setPen(qc(colors.TEXT_PRIMARY, 0.96))
        body_top = top + title_h + 3.0
        flags = int(
            Qt.AlignmentFlag.AlignLeft
            | Qt.AlignmentFlag.AlignTop
            | Qt.TextFlag.TextWordWrap
        )
        p.drawText(
            QRectF(text_left, body_top, text_w, self._body_height + 1.0),
            flags,
            self._display_text,
        )
        p.end()


class NotificationCenter(QWidget):
    """Bottom-left stack of translucent notifications shared by every window."""

    GAP = 8

    def __init__(
        self,
        parent: QWidget,
        *,
        margin: int = 18,
        max_visible: int = 4,
    ) -> None:
        super().__init__(parent)
        self._host = parent
        self._margin = max(8, int(margin))
        self._max_visible = max(1, int(max_visible))
        self._cards: list[NoticeCard] = []
        self.setObjectName("notificationCenter")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.hide()
        parent.installEventFilter(self)

    @property
    def cards(self) -> tuple[NoticeCard, ...]:
        return tuple(self._cards)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if watched is self._host and event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            if self._cards:
                self._layout_cards()
        return super().eventFilter(watched, event)

    def notify(self, level: str = "info", message: str = "") -> None:
        kind = normalize_notification_level(level)
        text = " ".join(str(message or "").split())
        if not text:
            return
        for card in self._cards:
            if not card.is_dismissed and card.level == kind and card.message == text:
                card.reset_timer()
                card.raise_()
                return
        while len(self._cards) >= self._max_visible:
            oldest = self._cards.pop(0)
            try:
                oldest.dismissed.disconnect(self._remove_card)
            except (RuntimeError, TypeError):
                pass
            oldest.hide()
            oldest.deleteLater()
        card = NoticeCard(kind, text, self)
        card.dismissed.connect(self._remove_card)
        self._cards.append(card)
        self._layout_cards()
        self.show()
        self.raise_()
        card.start()

    def _remove_card(self, card: NoticeCard) -> None:
        if card in self._cards:
            self._cards.remove(card)
        card.hide()
        card.deleteLater()
        if self._cards:
            self._layout_cards()
        else:
            self.hide()

    def _layout_cards(self) -> None:
        if not self._cards:
            self.hide()
            return
        host_w = max(1, self._host.width())
        max_width = max(180, min(NoticeCard.MAX_WIDTH, host_w - 2 * self._margin))
        width = max(card.preferred_width(max_width) for card in self._cards)
        width = min(width, max_width)
        sizes = [card.measure_size(width) for card in self._cards]
        total_h = sum(size.height() for size in sizes) + self.GAP * (len(sizes) - 1)
        host_h = max(1, self._host.height())
        top = max(self._margin, host_h - total_h - self._margin)
        self.setGeometry(self._margin, top, width, total_h)
        cursor = total_h
        for card, size in zip(reversed(self._cards), reversed(sizes)):
            cursor -= size.height()
            card.setFixedSize(size)
            card.move(0, cursor)
            card.update()
            cursor -= self.GAP
        self.raise_()
