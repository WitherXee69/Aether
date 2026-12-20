"""Connected Services card: demonstration service list with status colours."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QEvent, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from ui.icons import paint_icon
from ui.motion import dur
from ui.painting import qc
from ui.styles import colors
from ui.styles.theme import font
from .card import CardHeader, CollapsibleCard
from .common import footnote

# kind -> status colour
STATUS_COLORS: dict[str, str] = {
    "available": colors.GREEN,
    "connected": colors.CYAN,
    "warning": colors.AMBER,
    "offline": colors.RED,
}

# Demonstration entries only.  Nothing in this build connects to these tools.
DEMO_SERVICES: list[tuple[str, str, str, str]] = [
    ("Ollama", "ollama", "Running", "available"),
    ("OpenAI", "openai", "Connected", "connected"),
    ("Python Env", "python", "Ready", "available"),
    ("Minecraft", "minecraft", "Ready", "available"),
]

# Optional brand tint for monochrome custom icons.
ICON_TINTS: dict[str, str] = {
    "OpenAI": "#7DEBD3",
}


class ServiceRow(QWidget):
    """Single service line: icon, name and coloured status."""

    def __init__(self, name: str, icon: str, status: str, kind: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._name = name
        self._icon = icon
        self._status = status
        self._kind = kind if kind in STATUS_COLORS else "available"
        self._tint = ICON_TINTS.get(name, colors.TEXT_PRIMARY)
        self._hover = 0.0
        self._compact = False
        self.setFixedHeight(38)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setToolTip(f"{name} — demonstration entry (not connected)")

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)

    def set_compact(self, compact: bool) -> None:
        compact = bool(compact)
        if compact == self._compact:
            return
        self._compact = compact
        self.setFixedHeight(31 if compact else 38)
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
        self._animate(1.0)

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        self._animate(0.0)

    def set_status(self, status: str, kind: str) -> None:
        self._status = status
        self._kind = kind if kind in STATUS_COLORS else "available"
        self.update()

    def status(self) -> str:
        return self._status

    def kind(self) -> str:
        return self._kind

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        hover = self._hover
        compact = self._compact

        if hover > 0.01:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qc("#6DB8FF", 0.065 * hover))
            p.drawRoundedRect(QRectF(0, 1, w, h - 2), 10, 10)

        icon_size = 20.0 if compact else 24.0
        icon_y = (h - icon_size) / 2.0
        paint_icon(p, self._icon, QRectF(4, icon_y, icon_size, icon_size), QColor(self._tint), 1.85)

        name_color = QColor(
            int(208 + (240 - 208) * hover),
            int(224 + (248 - 224) * hover),
            int(244 + (255 - 244) * hover),
        )
        name_x = 33.0 if compact else 39.0
        p.setFont(font(12.6, 500) if compact else font(13.5, 500))
        p.setPen(name_color)
        p.drawText(
            QRectF(name_x, 0, w - name_x - 96, h),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._name,
        )

        status_color = QColor(STATUS_COLORS[self._kind])
        p.setFont(font(11.6, 600) if compact else font(12.5, 600))
        p.setPen(status_color)
        p.drawText(
            QRectF(w - 120, 0, 116, h),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            self._status,
        )
        p.end()


class ConnectedServicesCard(CollapsibleCard):
    """List of services with coloured status labels."""

    def __init__(self, parent: QWidget | None = None) -> None:
        header = CardHeader("Connected Services", dot_color=colors.GREEN)
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(14, 0, 14, 10)
        layout.setSpacing(0)
        self._body_layout = layout

        self._rows: dict[str, ServiceRow] = {}
        for name, icon, status, kind in DEMO_SERVICES:
            row = ServiceRow(name, icon, status, kind)
            self._rows[name] = row
            layout.addWidget(row)

        note_row = QHBoxLayout()
        note_row.setContentsMargins(4, 2, 4, 0)
        note_row.addStretch(1)
        self._note = footnote("Demo entries · no live connections")
        note_row.addWidget(self._note)
        layout.addLayout(note_row)

        super().__init__(header, body, parent)

    def set_compact(self, compact: bool) -> None:
        compact = bool(compact)
        self.header.set_compact(compact)
        for row in self._rows.values():
            row.set_compact(compact)
        if compact:
            self._body_layout.setContentsMargins(10, 0, 10, 7)
            self._note.setFont(font(9.5, 500, spacing=0.1))
        else:
            self._body_layout.setContentsMargins(14, 0, 14, 10)
            self._note.setFont(font(10.5, 500, spacing=0.2))
        self.refresh_geometry()

    def set_service_status(self, name: str, status: str, kind: str) -> None:
        """Update one row; intended for a future service-monitor backend."""
        row = self._rows.get(name)
        if row is not None:
            row.set_status(status, kind)

    def rows(self) -> dict[str, ServiceRow]:
        return dict(self._rows)
