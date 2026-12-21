from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QVBoxLayout, QWidget

from ui.icons import paint_icon
from ui.motion import dur
from ui.painting import clamp, draw_aether_mark, left_rounded_path, qc
from ui.styles.theme import display_font

NAV_ITEMS: list[tuple[str, str, str]] = [
    ("chat", "Chat", "chat"),
    ("memory", "Memory", "calendar"),
    ("tools", "Tools", "grid"),
]


def _mix_color(a: QColor, b: QColor, t: float) -> QColor:
    t = clamp(t)
    return QColor(
        int(a.red() + (b.red() - a.red()) * t),
        int(a.green() + (b.green() - a.green()) * t),
        int(a.blue() + (b.blue() - a.blue()) * t),
        int(a.alpha() + (b.alpha() - a.alpha()) * t),
    )


class BrandMark(QAbstractButton):
    """Aether sigil and wordmark at the top of the rail."""

    MARK_SIZE = 42.0
    MARK_CY = 27.0
    WORDMARK = "AETHER"

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(74, 72)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setToolTip("About Aether")
        self.setAccessibleName("Aether")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._name = "Aether"
        self._hover = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(160)
        self._anim.valueChanged.connect(self._on_hover)

    def _on_hover(self, value) -> None:
        self._hover = float(value)
        self.update()

    def _animate(self, target: float) -> None:
        self._anim.stop()
        self._anim.setDuration(dur(160))
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(target)
        self._anim.start()

    def enterEvent(self, event: QEvent) -> None:  # noqa: N802
        self._animate(1.0)

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        self._animate(0.0)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w = float(self.width())
        cx, cy = w / 2.0, self.MARK_CY
        hover = self._hover
        if hover > 0.01:
            p.setPen(QPen(qc("#FF9CCB", 0.22 * hover), 1.0))
            p.setBrush(qc("#FF7FBC", 0.08 * hover))
            p.drawEllipse(QPointF(cx, cy), 25, 25)
        size = self.MARK_SIZE
        draw_aether_mark(
            p,
            QRectF(cx - size / 2.0, cy - size / 2.0, size, size),
            glow=True,
            glow_strength=1.0 + 0.25 * hover,
        )

        # Tiny tracked wordmark anchors the sigil as the product identity.
        word = self._name.upper()
        size = 8.6
        spacing = 2.3
        word_font = display_font(size, 600, spacing=spacing)
        while size > 5.6 and QFontMetricsF(word_font).horizontalAdvance(word) > w - 8.0:
            size -= 0.4
            spacing = max(0.4, 2.3 * size / 8.6)
            word_font = display_font(size, 600, spacing=spacing)
        fm = QFontMetricsF(word_font)
        word = fm.elidedText(word, Qt.TextElideMode.ElideRight, w - 6.0)
        p.setFont(word_font)
        p.setPen(_mix_color(QColor("#CDA4C0"), QColor("#FFF2F8"), hover))
        p.drawText(
            QRectF(0.0, 51.0, w, 15.0),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            word,
        )
        p.end()

    def set_name(self, name: str) -> None:
        cleaned = " ".join(str(name or "").split()) or "Aether"
        if cleaned != self._name:
            self._name = cleaned
            self.setAccessibleName(cleaned)
            self.setToolTip(f"About {cleaned}")
            self.update()


class NavButton(QAbstractButton):
    """Icon-only rail entry with an animated sakura-glass active tile."""

    def __init__(self, key: str, label: str, icon: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.key = key
        self._label = label
        self._icon = icon
        self._hover = 0.0
        self._active = 0.0
        self.setCheckable(True)
        self.setFixedSize(48, 48)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setToolTip(label)
        self.setAccessibleName(label)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(160)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(self._set_hover)

        self._active_anim = QVariantAnimation(self)
        self._active_anim.setDuration(240)
        self._active_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._active_anim.valueChanged.connect(self._set_active_value)

    def _set_hover(self, value) -> None:
        self._hover = float(value)
        self.update()

    def _set_active_value(self, value) -> None:
        self._active = float(value)
        self.update()

    def _run(self, anim: QVariantAnimation, start: float, end: float, ms: int) -> None:
        anim.stop()
        duration = dur(ms)
        if duration == 0:
            anim.setDuration(0)
            anim.setStartValue(end)
            anim.setEndValue(end)
            anim.start()
            return
        anim.setDuration(duration)
        anim.setStartValue(start)
        anim.setEndValue(end)
        anim.start()

    def set_active(self, active: bool, *, animate: bool = True) -> None:
        self.setChecked(active)
        end = 1.0 if active else 0.0
        if animate:
            self._run(self._active_anim, self._active, end, 240)
        else:
            self._active_anim.stop()
            self._active = end
            self.update()

    def enterEvent(self, event: QEvent) -> None:  # noqa: N802
        self._run(self._hover_anim, self._hover, 1.0, 160)

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        self._run(self._hover_anim, self._hover, 0.0, 200)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        hover, active = self._hover, self._active
        tile = QRectF((w - 42) / 2, (h - 42) / 2, 42, 42)
        radius = 14.0

        hover_alpha = hover * (1.0 - 0.6 * active)
        if hover_alpha > 0.005:
            p.setPen(QPen(qc("#FFB2D6", 0.16 * hover_alpha), 1.0))
            p.setBrush(qc("#FF8CC4", 0.075 * hover_alpha))
            p.drawRoundedRect(tile, radius, radius)

        if active > 0.01:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(qc("#FF6FAE", 0.20 * active), 5.0))
            p.drawRoundedRect(tile.adjusted(-1.2, -1.2, 1.2, 1.2), radius + 1.2, radius + 1.2)

            fill = QLinearGradient(tile.topLeft(), tile.bottomRight())
            fill.setColorAt(0.0, qc("#FF7FBC", 0.44 * active))
            fill.setColorAt(0.5, qc("#9C3F88", 0.42 * active))
            fill.setColorAt(1.0, qc("#3C184A", 0.56 * active))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(fill)
            p.drawRoundedRect(tile, radius, radius)

            border = QLinearGradient(tile.topLeft(), tile.bottomRight())
            border.setColorAt(0.0, qc("#FFD2E6", 0.66 * active))
            border.setColorAt(0.55, qc("#FF8CC4", 0.38 * active))
            border.setColorAt(1.0, qc("#B46AC8", 0.32 * active))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(border, 1.15))
            p.drawRoundedRect(tile, radius, radius)

        icon_color = _mix_color(QColor("#A283A2"), QColor("#FFE6F2"), hover)
        icon_color = _mix_color(icon_color, QColor("#FFFFFF"), active)
        size = 20.0
        icon_rect = QRectF((w - size) / 2, (h - size) / 2, size, size)
        if active > 0.02:
            paint_icon(p, self._icon, icon_rect.adjusted(-1, -1, 1, 1), qc("#FF7FBC", 0.24 * active), 3.8)
        paint_icon(p, self._icon, icon_rect, icon_color, 1.75)

        # Tiny teal "live" bead on the active tile.
        bead_c = QPointF(tile.right() - 5.0, tile.bottom() - 5.0)
        if active > 0.02:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qc("#22102E", 0.95 * active))
            p.drawEllipse(bead_c, 5.0, 5.0)
            p.setBrush(qc("#5FE7E0", 0.96 * active))
            p.drawEllipse(bead_c, 2.6, 2.6)
        p.end()


def draw_avatar(p: QPainter, rect: QRectF, glow: bool = True) -> None:
    """Circular avatar: a quiet figure silhouette over a sakura-to-plum wash."""
    c = rect.center()
    r = min(rect.width(), rect.height()) / 2.0
    if glow:
        halo = QRadialGradient(c, r * 1.55)
        halo.setColorAt(0.0, QColor(255, 140, 195, 88))
        halo.setColorAt(0.55, QColor(122, 190, 226, 30))
        halo.setColorAt(1.0, QColor(255, 120, 180, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(c, r * 1.55, r * 1.55)

    inner = r - 1.0
    clip = QPainterPath()
    clip.addEllipse(c, inner, inner)
    p.save()
    p.setClipPath(clip)

    bg = QLinearGradient(rect.left(), rect.top(), rect.right(), rect.bottom())
    bg.setColorAt(0.0, QColor("#FFC0DD"))
    bg.setColorAt(0.42, QColor("#FF5FA4"))
    bg.setColorAt(1.0, QColor("#57226B"))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(bg)
    p.drawRect(rect)

    sheen = QRadialGradient(QPointF(c.x() - r * 0.35, c.y() - r * 0.42), r * 1.05)
    sheen.setColorAt(0.0, QColor(255, 240, 247, 118))
    sheen.setColorAt(0.6, QColor(255, 190, 220, 0))
    p.setBrush(sheen)
    p.drawRect(rect)

    # Shoulders and head in a deep plum silhouette.
    p.setBrush(QColor("#1D0A2A"))
    p.drawEllipse(QPointF(c.x(), c.y() + r * 1.02), r * 0.78, r * 0.62)
    p.drawEllipse(QPointF(c.x(), c.y() - r * 0.14), r * 0.32, r * 0.37)

    # Small rim highlight on the crown.
    p.setBrush(QColor(255, 224, 240, 82))
    p.drawEllipse(QPointF(c.x() - r * 0.10, c.y() - r * 0.29), r * 0.14, r * 0.17)
    p.restore()

    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(255, 235, 244, 72), 1.2))
    p.drawEllipse(c, inner, inner)


class AvatarButton(QAbstractButton):
    """Circular profile avatar with a hover halo."""

    def __init__(self, size: int = 44, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._size = size
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setToolTip("Profile (preview build)")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._hover = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(160)
        self._anim.valueChanged.connect(self._on_hover_value)

    def _on_hover_value(self, value) -> None:
        self._hover = float(value)
        self.update()

    def _animate(self, target: float) -> None:
        self._anim.stop()
        self._anim.setDuration(dur(160))
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(target)
        self._anim.start()

    def enterEvent(self, event: QEvent) -> None:  # noqa: N802
        self._animate(1.0)

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        self._animate(0.0)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        size = (self._size - 8.0) + 2.0 * self._hover
        rect = QRectF((w - size) / 2, (h - size) / 2, size, size)
        draw_avatar(p, rect, glow=True)
        if self._hover > 0.01:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(qc("#FFFFFF", 0.55 * self._hover), 1.4))
            p.drawEllipse(rect.center(), size / 2 - 0.7, size / 2 - 0.7)
        p.end()


class Sidebar(QWidget):
    """Fixed width navigation rail (icons only)."""

    navigationChanged = Signal(str)
    profileClicked = Signal()
    infoClicked = Signal()

    WIDTH = 86

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedWidth(self.WIDTH)
        self._corner_radius = 20.0
        self._buttons: dict[str, NavButton] = {}
        self._active_key = "chat"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 18, 0, 20)
        layout.setSpacing(0)

        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(0, 0, 0, 0)
        brand_row.addStretch(1)
        self.brand = BrandMark()
        self.brand.clicked.connect(self.infoClicked)
        brand_row.addWidget(self.brand)
        brand_row.addStretch(1)
        layout.addLayout(brand_row)

        layout.addStretch(4)

        nav = QVBoxLayout()
        nav.setContentsMargins(0, 0, 0, 0)
        nav.setSpacing(10)
        for key, label, icon in NAV_ITEMS:
            button = NavButton(key, label, icon)
            button.clicked.connect(lambda _checked=False, k=key: self._on_nav_clicked(k))
            self._buttons[key] = button
            nav.addWidget(button, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addLayout(nav)

        layout.addStretch(4)

        self.avatar = AvatarButton(42)
        self.avatar.clicked.connect(self.profileClicked)
        layout.addWidget(self.avatar, 0, Qt.AlignmentFlag.AlignHCenter)
        self._avatar_gap = QWidget()
        self._avatar_gap.setFixedHeight(4)
        layout.addWidget(self._avatar_gap)

        self.settings_button = NavButton("settings", "Settings", "settings")
        self.settings_button.clicked.connect(lambda _checked=False: self._on_nav_clicked("settings"))
        self._buttons["settings"] = self.settings_button
        layout.addWidget(self.settings_button, 0, Qt.AlignmentFlag.AlignHCenter)

        self.set_active("chat", animate=False)

    # -------------------------------------------------------------- behaviour

    def _on_nav_clicked(self, key: str) -> None:
        if key == self._active_key:
            self._buttons[key].setChecked(True)
            return
        self.set_active(key, animate=True)
        self.navigationChanged.emit(key)

    def set_active(self, key: str, *, animate: bool = True) -> None:
        if key not in self._buttons:
            return
        self._active_key = key
        for name, button in self._buttons.items():
            button.setChecked(name == key)
            button.set_active(name == key, animate=animate)

    def active_key(self) -> str:
        return self._active_key

    def set_corner_radius(self, radius: float) -> None:
        if radius != self._corner_radius:
            self._corner_radius = radius
            self.update()

    def set_companion_name(self, name: str) -> None:
        self.brand.set_name(name)

    # --------------------------------------------------------------- painting

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        path = left_rounded_path(QRectF(0, 0, w, h), self._corner_radius)

        bg = QLinearGradient(0, 0, 0, h)
        bg.setColorAt(0.0, QColor(34, 14, 44, 194))
        bg.setColorAt(0.42, QColor(22, 9, 32, 168))
        bg.setColorAt(1.0, QColor(13, 4, 20, 212))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bg)
        p.drawPath(path)

        p.save()
        p.setClipPath(path)
        bottom_glow = QRadialGradient(QPointF(w * 0.3, h * 0.84), max(w * 1.35, h * 0.62))
        bottom_glow.setColorAt(0.0, QColor(255, 111, 174, 40))
        bottom_glow.setColorAt(0.42, QColor(196, 66, 142, 15))
        bottom_glow.setColorAt(0.78, QColor(150, 52, 140, 0))
        bottom_glow.setColorAt(1.0, QColor(150, 52, 140, 0))
        p.setBrush(bottom_glow)
        p.drawRect(QRectF(0, 0, w, h))

        top_glow = QRadialGradient(QPointF(w * 0.5, h * 0.03), max(w * 1.4, h * 0.36))
        top_glow.setColorAt(0.0, QColor(95, 231, 224, 22))
        top_glow.setColorAt(0.5, QColor(95, 231, 224, 5))
        top_glow.setColorAt(1.0, QColor(95, 231, 224, 0))
        p.setBrush(top_glow)
        p.drawRect(QRectF(0, 0, w, h))
        p.restore()

        # Hairline separating rail from the canvas.
        edge = QLinearGradient(0, 0, 0, h)
        edge.setColorAt(0.0, QColor(255, 190, 222, 0))
        edge.setColorAt(0.2, QColor(255, 190, 222, 58))
        edge.setColorAt(0.75, QColor(255, 150, 200, 32))
        edge.setColorAt(1.0, QColor(255, 150, 200, 0))
        p.setPen(QPen(edge, 1.0))
        p.drawLine(QPointF(w - 0.5, 0), QPointF(w - 0.5, h))
        p.end()
