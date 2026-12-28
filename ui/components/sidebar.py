from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QVBoxLayout, QWidget

from ui.icons import paint_icon
from ui.motion import dur
from ui.painting import clamp, draw_aether_mark, left_rounded_path, qc
from ui.styles.theme import display_font
from .sidebar_widgets import AvatarButton, BrandMark, NAV_ITEMS, NavButton, _mix_color, draw_avatar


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
