from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ui.motion import dur
from ui.painting import clamp, qc
from ui.styles import colors
from ui.styles.theme import font
from .common import make_label


def _lerp_color(a: QColor, b: QColor, t: float) -> QColor:
    t = clamp(t)
    return QColor(
        int(a.red() + (b.red() - a.red()) * t),
        int(a.green() + (b.green() - a.green()) * t),
        int(a.blue() + (b.blue() - a.blue()) * t),
        int(a.alpha() + (b.alpha() - a.alpha()) * t),
    )


class ToggleSwitch(QAbstractButton):
    """iOS-style animated toggle."""

    def __init__(self, checked: bool = True, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self._pos = 1.0 if checked else 0.0
        self.setFixedSize(48, 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._hovered = False
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(180)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)
        self.toggled.connect(self._on_toggled)

    def _on_anim(self, value) -> None:
        self._pos = float(value)
        self.update()

    def _on_toggled(self, checked: bool) -> None:
        self._anim.stop()
        ms = dur(180)
        self._anim.setDuration(ms)
        if ms == 0:
            self._pos = 1.0 if checked else 0.0
            self.update()
            return
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def sync(self, checked: bool) -> None:
        """Reflect an external state change without re-emitting ``toggled``."""
        self.blockSignals(True)
        self.setChecked(checked)
        self.blockSignals(False)
        self._on_toggled(checked)

    def enterEvent(self, event: QEvent) -> None:  # noqa: N802
        self._hovered = True
        self.update()

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        self._hovered = False
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        rect = QRectF(1, (h - 22) / 2, w - 2, 22)
        pos = clamp(self._pos)

        off_fill = QColor("#2A1538")
        on_a = QColor("#FF6FAE")
        on_b = QColor("#D6478F")
        track_top = QColor(
            int(off_fill.red() + (on_a.red() - off_fill.red()) * pos),
            int(off_fill.green() + (on_a.green() - off_fill.green()) * pos),
            int(off_fill.blue() + (on_a.blue() - off_fill.blue()) * pos),
        )
        track_bottom = QColor(
            int(off_fill.red() + (on_b.red() - off_fill.red()) * pos),
            int((off_fill.green() + 8) + (on_b.green() - off_fill.green() - 8) * pos),
            int((off_fill.blue() + 4) + (on_b.blue() - off_fill.blue() - 4) * pos),
        )
        if pos > 0.02:
            p.setPen(QPen(qc("#FF7FBC", 0.20 * pos * (1.3 if self._hovered else 1.0)), 5.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 11, 11)

        grad = QLinearGradient(rect.left(), rect.top(), rect.right(), rect.bottom())
        grad.setColorAt(0.0, track_top)
        grad.setColorAt(1.0, track_bottom)
        p.setBrush(grad)
        border = _lerp_color(QColor(84, 46, 100), QColor(255, 200, 228), pos)
        p.setPen(QPen(border, 1.0))
        p.drawRoundedRect(rect, 11, 11)

        knob_r = 8.0
        x = rect.left() + 11.0 + (rect.width() - 22.0) * pos
        c = QPointF(x, rect.center().y())
        if pos > 0.05:
            glow = QRadialGradient(c, 14)
            glow.setColorAt(0.0, QColor(255, 196, 224, int(120 * pos)))
            glow.setColorAt(1.0, QColor(255, 196, 224, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(glow)
            p.drawEllipse(c, 14, 14)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#FFF4FA") if pos > 0.5 else QColor("#C9AEC6"))
        p.drawEllipse(c, knob_r, knob_r)
        p.end()


class SettingRow(QWidget):
    """Label + description + toggle switch."""

    toggled = Signal(bool)

    def __init__(self, title: str, description: str, checked: bool = True, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        texts = QVBoxLayout()
        texts.setContentsMargins(0, 0, 0, 0)
        texts.setSpacing(3)
        texts.addWidget(make_label(title, font(14.5, 600), colors.TEXT_PRIMARY))
        texts.addWidget(make_label(description, font(12.5, 400), colors.TEXT_SECONDARY, wrap=True))
        layout.addLayout(texts, 1)

        self.switch = ToggleSwitch(checked)
        self.switch.toggled.connect(self.toggled)
        layout.addWidget(self.switch, 0, Qt.AlignmentFlag.AlignVCenter)


class _InfoRow(QWidget):
    """Read-only label/value row used by settings summary cards."""

    def __init__(
        self,
        title: str,
        value: str = "",
        *,
        value_color: str = colors.TEXT_PRIMARY,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 3, 0, 3)
        layout.setSpacing(16)
        label = make_label(title, font(12.5, 500), colors.TEXT_SECONDARY)
        label.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        layout.addWidget(label, 0, Qt.AlignmentFlag.AlignTop)
        self.value_label = make_label(value, font(12.5, 600), value_color, wrap=True)
        self.value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self.value_label, 1)

    def set(self, value: str, color: str | None = None) -> None:
        self.value_label.setText(value or "\u2014")
        if color is not None:
            c = QColor(color)
            self.value_label.setStyleSheet(
                f"color: rgba({c.red()}, {c.green()}, {c.blue()}, {c.alpha()}); background: transparent;"
            )


class _ProviderCard(QFrame):
    """Catalog card for one backend provider."""

    editClicked = Signal(str)

    def __init__(self, spec: dict, active: bool, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.spec = spec
        self.provider_id = spec["id"]
        self.setObjectName("providerCardActive" if active else "providerCard")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setMinimumHeight(162)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(7)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(8)
        name = make_label(spec["label"], font(15, 600), colors.TEXT_PRIMARY)
        name.setWordWrap(True)
        top.addWidget(name, 1)
        tag = QLabel("ACTIVE" if active else "AVAILABLE")
        tag.setObjectName("providerActiveBadge" if active else "providerTag")
        tag.setFont(font(9.2, 700, spacing=0.8))
        tag.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        top.addWidget(tag, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(top)

        hint = spec["hint"] or "Provider supplied by the backend engine."
        hint_label = make_label(hint, font(11.5, 400), colors.TEXT_SECONDARY, wrap=True)
        layout.addWidget(hint_label)

        meta_parts = []
        if spec["model"]:
            meta_parts.append(f"Model: {spec['model']}")
        if spec["base_url"]:
            meta_parts.append(spec["base_url"])
        if meta_parts:
            meta = make_label("  \u00b7  ".join(meta_parts), font(10.8, 500), colors.TEXT_MUTED, wrap=True)
            layout.addWidget(meta)

        layout.addStretch(1)
        bottom = QHBoxLayout()
        bottom.setContentsMargins(0, 0, 0, 0)
        bottom.setSpacing(8)
        key_text = "API key required" if spec["requires_key"] else "No API key required"
        key_color = colors.AMBER if spec["requires_key"] else colors.GREEN
        bottom.addWidget(make_label(key_text, font(10.8, 600), key_color), 0, Qt.AlignmentFlag.AlignVCenter)
        bottom.addStretch(1)
        self.edit_button = QPushButton("Edit")
        self.edit_button.setObjectName("smallGhostButton")
        self.edit_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.edit_button.setFixedHeight(30)
        self.edit_button.clicked.connect(lambda _checked=False: self.editClicked.emit(self.provider_id))
        bottom.addWidget(self.edit_button)
        layout.addLayout(bottom)
