from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QSizePolicy, QVBoxLayout, QWidget

from ui.components.common import make_label
from ui.icons import paint_icon
from ui.painting import draw_aether_mark
from ui.styles import colors
from ui.styles.theme import display_font, font


RAIL_WIDTH = 268
TOTAL_STEPS = 4

STEPS: tuple[tuple[str, str], ...] = (
    ("Welcome", "Meet your companion"),
    ("Identity", "Names and greetings"),
    ("AI connection", "Link an LLM provider"),
    ("Ready", "Enter your workspace"),
)


class _StepRail(QWidget):
    def __init__(self, companion_name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.companion_name = companion_name
        self._current = 0
        self.setFixedWidth(RAIL_WIDTH)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def set_current(self, index: int) -> None:
        index = max(0, min(TOTAL_STEPS - 1, int(index)))
        if index != self._current:
            self._current = index
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = float(self.width()), float(self.height())

        bg = QLinearGradient(0, 0, 0, h)
        bg.setColorAt(0.0, QColor(43, 17, 56, 214))
        bg.setColorAt(0.48, QColor(27, 11, 39, 200))
        bg.setColorAt(1.0, QColor(15, 6, 23, 216))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bg)
        p.drawRect(QRectF(0, 0, w, h))

        teal_glow = QRadialGradient(QPointF(w * 0.18, 0.0), w * 1.05)
        teal_glow.setColorAt(0.0, QColor(95, 231, 224, 28))
        teal_glow.setColorAt(0.55, QColor(95, 231, 224, 6))
        teal_glow.setColorAt(1.0, QColor(95, 231, 224, 0))
        p.setBrush(teal_glow)
        p.drawRect(QRectF(0, 0, w, h))

        pink_glow = QRadialGradient(QPointF(w * 0.25, h * 0.96), w * 1.15)
        pink_glow.setColorAt(0.0, QColor(255, 111, 174, 38))
        pink_glow.setColorAt(0.55, QColor(200, 70, 150, 12))
        pink_glow.setColorAt(1.0, QColor(180, 60, 150, 0))
        p.setBrush(pink_glow)
        p.drawRect(QRectF(0, 0, w, h))

        edge = QLinearGradient(0, 0, 0, h)
        edge.setColorAt(0.0, QColor(255, 190, 222, 0))
        edge.setColorAt(0.2, QColor(255, 190, 222, 62))
        edge.setColorAt(0.8, QColor(255, 150, 200, 32))
        edge.setColorAt(1.0, QColor(255, 150, 200, 0))
        p.setPen(QPen(edge, 1.0))
        p.drawLine(QPointF(w - 0.5, 0), QPointF(w - 0.5, h))

        # Brand header
        mark = 46.0
        draw_aether_mark(p, QRectF(30.0, 28.0, mark, mark), glow=True, glow_strength=1.0)
        p.setFont(display_font(14.5, 700, spacing=2.3))
        p.setPen(QColor("#FFF1F8"))
        name = QFontMetricsF(p.font()).elidedText(self.companion_name.upper(), Qt.TextElideMode.ElideRight, w - 104)
        p.drawText(QRectF(88.0, 33.0, w - 104, 20.0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, name)
        p.setFont(font(8.8, 700, spacing=1.7))
        p.setPen(QColor(colors.CYBER_SOFT))
        p.drawText(
            QRectF(88.0, 52.0, w - 104, 14.0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "COMPANION SETUP",
        )

        p.setPen(QPen(QColor(255, 170, 214, 32), 1.0))
        p.drawLine(QPointF(30.0, 98.0), QPointF(w - 30.0, 98.0))

        # Steps
        top = 122.0
        row_h = 74.0
        node_x = 46.0
        for index, (title, subtitle) in enumerate(STEPS):
            y = top + index * row_h
            cy = y + 22.0
            active = index == self._current
            complete = index < self._current
            if index < TOTAL_STEPS - 1:
                line_top = QPointF(node_x, cy + 16.0)
                line_bottom = QPointF(node_x, cy + row_h - 16.0)
                p.setPen(QPen(QColor(111, 232, 185, 96) if complete else QColor(255, 160, 205, 26), 1.2))
                p.drawLine(line_top, line_bottom)

            if active:
                halo = QRadialGradient(QPointF(node_x, cy), 26.0)
                halo.setColorAt(0.0, QColor(255, 111, 174, 86))
                halo.setColorAt(1.0, QColor(255, 111, 174, 0))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(halo)
                p.drawEllipse(QPointF(node_x, cy), 26.0, 26.0)
                fill = QLinearGradient(node_x - 13, cy - 13, node_x + 13, cy + 13)
                fill.setColorAt(0.0, QColor("#FF8AC2"))
                fill.setColorAt(1.0, QColor("#D43E8C"))
                p.setBrush(fill)
                p.setPen(QPen(QColor(255, 226, 240, 200), 1.2))
                p.drawEllipse(QPointF(node_x, cy), 13.0, 13.0)
                p.setFont(font(11.5, 700))
                p.setPen(QColor("#FFFFFF"))
                p.drawText(
                    QRectF(node_x - 13, cy - 13, 26, 26),
                    Qt.AlignmentFlag.AlignCenter,
                    str(index + 1),
                )
            elif complete:
                p.setBrush(QColor(111, 232, 185, 30))
                p.setPen(QPen(QColor(111, 232, 185, 150), 1.2))
                p.drawEllipse(QPointF(node_x, cy), 13.0, 13.0)
                paint_icon(
                    p,
                    "check",
                    QRectF(node_x - 6.5, cy - 6.5, 13.0, 13.0),
                    QColor("#8FF7F1"),
                    2.1,
                )
            else:
                p.setBrush(QColor(255, 255, 255, 9))
                p.setPen(QPen(QColor(255, 160, 205, 58), 1.2))
                p.drawEllipse(QPointF(node_x, cy), 13.0, 13.0)
                p.setFont(font(11.2, 600))
                p.setPen(QColor("#A082A0"))
                p.drawText(
                    QRectF(node_x - 13, cy - 13, 26, 26),
                    Qt.AlignmentFlag.AlignCenter,
                    str(index + 1),
                )

            title_color = "#FFF1F8" if active else ("#E8D1E4" if complete else "#9C82A2")
            sub_color = "#D8B7D0" if active else ("#B596B8" if complete else "#7C6584")
            p.setFont(font(13.4, 600))
            p.setPen(QColor(title_color))
            p.drawText(
                QRectF(74.0, y + 4.0, w - 92.0, 22.0),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                title,
            )
            p.setFont(font(11.2, 400))
            p.setPen(QColor(sub_color))
            p.drawText(
                QRectF(74.0, y + 25.0, w - 92.0, 18.0),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                subtitle,
            )

        # Footer notes
        note_rect = QRectF(30.0, h - 96.0, w - 58.0, 70.0)
        p.setFont(font(10.6, 400))
        p.setPen(QColor(135, 110, 143))
        p.drawText(
            note_rect,
            int(Qt.TextFlag.TextWordWrap) | int(Qt.AlignmentFlag.AlignLeft) | int(Qt.AlignmentFlag.AlignTop),
            "Setup stays on this device. API keys are handed to your backend socket and are never saved by this interface.",
        )
        p.end()


class _PreviewSigil(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(46, 46)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        draw_aether_mark(p, QRectF(1.0, 1.0, 44.0, 44.0), glow=True, glow_strength=1.0)
        p.end()


class _PreviewHeading(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._text = ""
        self.setMinimumWidth(320)
        self.setFixedHeight(44)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def set_text(self, text: str) -> None:
        if text != self._text:
            self._text = text
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = float(self.width()), float(self.height())
        text = self._text or "Hey Wither, I\u2019m Aether"
        pixel = 27.0
        text_font = display_font(pixel, 600, spacing=-0.2)
        fm = QFontMetricsF(text_font)
        while pixel > 15.0 and fm.horizontalAdvance(text) > w - 4.0:
            pixel -= 1.0
            text_font = display_font(pixel, 600, spacing=-0.2)
            fm = QFontMetricsF(text_font)
        text = fm.elidedText(text, Qt.TextElideMode.ElideRight, w - 2.0)
        grad = QLinearGradient(0, 0, w, 0)
        grad.setColorAt(0.0, QColor("#FFFFFF"))
        grad.setColorAt(0.52, QColor("#FFE7F1"))
        grad.setColorAt(1.0, QColor("#FFA8D0"))
        p.setFont(text_font)
        p.setPen(QPen(grad, 1.0))
        p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
        p.end()


class _CardIcon(QWidget):
    def __init__(self, icon: str, accent: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._icon = icon
        self._accent = QColor(accent)
        self.setFixedSize(34, 34)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(1.0, 1.0, 32.0, 32.0)
        fill = QLinearGradient(rect.topLeft(), rect.bottomRight())
        fill.setColorAt(0.0, QColor(self._accent.red(), self._accent.green(), self._accent.blue(), 70))
        fill.setColorAt(1.0, QColor(33, 15, 46, 220))
        p.setBrush(fill)
        p.setPen(QPen(QColor(self._accent.red(), self._accent.green(), self._accent.blue(), 120), 1.0))
        p.drawRoundedRect(rect, 10.0, 10.0)
        paint_icon(
            p,
            self._icon,
            QRectF(9.0, 9.0, 16.0, 16.0),
            self._accent.lighter(150),
            1.8,
        )
        p.end()


class _FeatureCard(QFrame):
    def __init__(self, icon: str, title: str, description: str, accent: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("setupCard")
        self.setFixedHeight(136)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 14, 14, 12)
        layout.setSpacing(6)
        layout.addWidget(_CardIcon(icon, accent))
        layout.addSpacing(1)
        layout.addWidget(make_label(title, font(13.2, 600), colors.TEXT_PRIMARY))
        desc = make_label(description, font(11.2, 400), colors.TEXT_SECONDARY, wrap=True)
        desc.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        layout.addWidget(desc, 1)


def _form_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("formLabel")
    return label


def _form_hint(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("formHint")
    label.setWordWrap(True)
    return label


def _line_edit(placeholder: str = "", *, password: bool = False) -> QLineEdit:
    edit = QLineEdit()
    edit.setObjectName("formInput")
    edit.setPlaceholderText(placeholder)
    edit.setClearButtonEnabled(False)
    if password:
        edit.setEchoMode(QLineEdit.EchoMode.Password)
    edit.setAttribute(Qt.WidgetAttribute.WA_MacShowFocusRect, False)
    edit.setMinimumHeight(40)
    return edit


class _SummaryRow(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        self.key_label = make_label("", font(12.2, 500), colors.TEXT_MUTED)
        self.key_label.setFixedWidth(118)
        layout.addWidget(self.key_label)
        self.value_label = make_label("", font(13.0, 500), colors.TEXT_PRIMARY, wrap=True)
        layout.addWidget(self.value_label, 1)

    def set(self, key: str, value: str, color: str = colors.TEXT_PRIMARY) -> None:
        self.key_label.setText(key)
        self.value_label.setText(value)
        self.value_label.setStyleSheet(f"color: {color}; background: transparent; font-weight: 500;")
