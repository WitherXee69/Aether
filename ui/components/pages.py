"""Secondary pages: Tools, Memory, Permissions and Settings placeholders."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import (
    QAbstractButton,
    QHBoxLayout,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ui.icons import paint_icon
from ui.motion import dur, motion
from ui.painting import clamp, qc
from ui.styles import colors
from ui.styles.theme import font
from .common import make_label


class GlassPanel(QWidget):
    """Rounded translucent panel used by the placeholder pages."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        radius = 18.0
        fill = QLinearGradient(0, 0, 0, h)
        fill.setColorAt(0.0, QColor(18, 31, 52, 228))
        fill.setColorAt(1.0, QColor(12, 22, 38, 224))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fill)
        p.drawRoundedRect(rect, radius, radius)

        hi = QLinearGradient(rect.left(), 0, rect.right(), 0)
        hi.setColorAt(0.0, QColor(110, 200, 255, 0))
        hi.setColorAt(0.25, QColor(110, 200, 255, 42))
        hi.setColorAt(0.7, QColor(110, 200, 255, 10))
        hi.setColorAt(1.0, QColor(110, 200, 255, 0))
        p.setPen(QPen(hi, 1.2))
        p.drawLine(QPointF(rect.left() + 14, 1.1), QPointF(rect.right() - 14, 1.1))

        border = QLinearGradient(0, 0, 0, h)
        border.setColorAt(0.0, QColor(46, 78, 118, 235))
        border.setColorAt(1.0, QColor(30, 52, 84, 215))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(border, 1.0))
        p.drawRoundedRect(rect, radius, radius)
        p.end()


class _IconTile(QWidget):
    """Glowing rounded-square icon tile."""

    def __init__(self, icon: str, accent: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._icon = icon
        self._accent = QColor(accent)
        self.setFixedSize(QSize(76, 76))
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        c = QPointF(w / 2, h / 2)
        halo = QRadialGradient(c, w * 0.72)
        halo.setColorAt(0.0, qc(self._accent, 0.30))
        halo.setColorAt(0.6, qc(self._accent, 0.08))
        halo.setColorAt(1.0, qc(self._accent, 0.0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(c, w * 0.72, w * 0.72)

        tile = QRectF(8, 8, w - 16, h - 16)
        fill = QLinearGradient(tile.left(), tile.top(), tile.right(), tile.bottom())
        fill.setColorAt(0.0, qc(self._accent, 0.22))
        fill.setColorAt(1.0, QColor(16, 30, 52, 235))
        p.setBrush(fill)
        p.setPen(QPen(qc(self._accent, 0.62), 1.2))
        p.drawRoundedRect(tile, 18, 18)
        paint_icon(p, self._icon, tile.adjusted(15, 15, -15, -15), self._accent.lighter(118), 1.85)
        p.end()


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

        off_fill = QColor("#152238")
        on_a = QColor("#00B7F0")
        on_b = QColor("#3B7BFF")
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
            p.setPen(QPen(qc("#2BC8FF", 0.16 * pos * (1.3 if self._hovered else 1.0)), 5.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 11, 11)

        grad = QLinearGradient(rect.left(), rect.top(), rect.right(), rect.bottom())
        grad.setColorAt(0.0, track_top)
        grad.setColorAt(1.0, track_bottom)
        p.setBrush(grad)
        border = _lerp_color(QColor(46, 74, 110), QColor(120, 226, 255), pos)
        p.setPen(QPen(border, 1.0))
        p.drawRoundedRect(rect, 11, 11)

        knob_r = 8.0
        x = rect.left() + 11.0 + (rect.width() - 22.0) * pos
        c = QPointF(x, rect.center().y())
        if pos > 0.05:
            glow = QRadialGradient(c, 14)
            glow.setColorAt(0.0, QColor(160, 235, 255, int(110 * pos)))
            glow.setColorAt(1.0, QColor(160, 235, 255, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(glow)
            p.drawEllipse(c, 14, 14)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#F4FAFF") if pos > 0.5 else QColor("#B9C9E0"))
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


class PlaceholderPage(QWidget):
    """Clean 'not connected yet' page for a future Aether module."""

    def __init__(
        self,
        *,
        icon: str,
        eyebrow: str,
        title: str,
        description: str,
        accent: str = colors.CYAN,
        badge: str | None = None,
        footnote_text: str | None = None,
        extra: QWidget | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._accent = accent
        outer = QVBoxLayout(self)
        outer.setContentsMargins(36, 22, 26, 18)
        outer.setSpacing(14)

        panel = GlassPanel()
        panel_layout = QHBoxLayout(panel)
        panel_layout.setContentsMargins(30, 30, 34, 30)
        panel_layout.setSpacing(26)

        tile = _IconTile(icon, accent)
        panel_layout.addWidget(tile, 0, Qt.AlignmentFlag.AlignTop)

        texts = QVBoxLayout()
        texts.setContentsMargins(0, 2, 0, 0)
        texts.setSpacing(0)
        texts.addWidget(make_label(eyebrow.upper(), font(11, 700, spacing=2.2), accent))
        texts.addSpacing(6)
        texts.addWidget(make_label(title, object_name="pageTitle", text_font=font(30, 700, spacing=-0.3)))
        texts.addSpacing(8)
        desc = make_label(description, font(14.5, 400), colors.TEXT_SECONDARY, wrap=True)
        desc.setMaximumWidth(620)
        desc.setStyleSheet(f"color: {colors.TEXT_SECONDARY}; background: transparent;")
        texts.addWidget(desc)
        texts.addSpacing(16)
        if badge:
            from PySide6.QtWidgets import QLabel

            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            badge_label = QLabel(badge)
            badge_label.setObjectName("badgeAmber" if accent == colors.AMBER else "badge")
            badge_label.setFont(font(12, 600))
            badge_label.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            row.addWidget(badge_label)
            row.addStretch(1)
            texts.addLayout(row)
        texts.addStretch(1)
        panel_layout.addLayout(texts, 1)
        outer.addWidget(panel)

        if extra is not None:
            extra_panel = GlassPanel()
            extra_layout = QVBoxLayout(extra_panel)
            extra_layout.setContentsMargins(24, 20, 24, 20)
            extra_layout.setSpacing(8)
            extra_layout.addWidget(extra)
            outer.addWidget(extra_panel)

        if footnote_text:
            note = make_label(footnote_text, font(12, 400), qc(colors.TEXT_MUTED, 0.9), wrap=True)
            outer.addSpacing(2)
            outer.addWidget(note)
        outer.addStretch(1)


def build_tools_page() -> PlaceholderPage:
    return PlaceholderPage(
        icon="tools",
        eyebrow="Capabilities",
        title="Tools",
        description=(
            "Tool integrations are not part of this preview. When Aether's tool engine "
            "arrives, connected tools, their inputs and their results will be managed here."
        ),
        accent=colors.CYAN,
        badge="Coming soon",
        footnote_text="Reserved for the future Aether tool engine — nothing is executed from this page.",
    )


def build_memory_page() -> PlaceholderPage:
    return PlaceholderPage(
        icon="memory",
        eyebrow="Knowledge",
        title="Memory",
        description=(
            "Aether's memory system is not connected yet. This space will hold saved notes, "
            "projects and everything you ask Aether to remember across conversations."
        ),
        accent=colors.VIOLET,
        badge="Not connected",
        footnote_text="Reserved for the future Aether memory system — no data is stored in this build.",
    )


def build_permissions_page() -> PlaceholderPage:
    return PlaceholderPage(
        icon="permissions",
        eyebrow="Trust & safety",
        title="Permissions",
        description=(
            "Nothing to review yet. Requests from tools and the assistant will appear here "
            "for your approval once the permissions engine is in place."
        ),
        accent=colors.GREEN,
        badge="No pending requests",
        footnote_text="Reserved for the future Aether permissions engine.",
    )


def build_settings_page() -> PlaceholderPage:
    row = SettingRow(
        "Interface animations",
        "Enable or disable motion across the interface — hovering, card transitions and the Aether Core.",
        checked=motion.enabled,
    )

    def _apply(enabled: bool) -> None:
        motion.enabled = enabled

    row.toggled.connect(_apply)
    motion.enabledChanged.connect(lambda enabled: _sync_switch(row, enabled))
    return PlaceholderPage(
        icon="settings",
        eyebrow="Preferences",
        title="Settings",
        description=(
            "Interface preferences for this preview build. Turning animations off keeps every "
            "component fully usable while removing motion and the live core animation."
        ),
        accent=colors.CYAN,
        badge="Preview preferences",
        footnote_text="More settings will appear here as Aether gains additional capabilities.",
        extra=row,
    )


def _sync_switch(row: SettingRow, enabled: bool) -> None:
    if row.switch.isChecked() != enabled:
        row.switch.sync(enabled)
