from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from ui.icons import paint_icon
from ui.painting import qc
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
        fill.setColorAt(0.0, QColor(46, 22, 60, 224))
        fill.setColorAt(1.0, QColor(24, 10, 36, 230))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fill)
        p.drawRoundedRect(rect, radius, radius)

        hi = QLinearGradient(rect.left(), 0, rect.right(), 0)
        hi.setColorAt(0.0, QColor(255, 214, 234, 0))
        hi.setColorAt(0.25, QColor(255, 214, 234, 50))
        hi.setColorAt(0.7, QColor(200, 246, 242, 14))
        hi.setColorAt(1.0, QColor(200, 246, 242, 0))
        p.setPen(QPen(hi, 1.2))
        p.drawLine(QPointF(rect.left() + 14, 1.1), QPointF(rect.right() - 14, 1.1))

        border = QLinearGradient(0, 0, 0, h)
        border.setColorAt(0.0, QColor(255, 150, 200, 110))
        border.setColorAt(1.0, QColor(95, 210, 208, 62))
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
        fill.setColorAt(0.0, qc(self._accent, 0.26))
        fill.setColorAt(1.0, QColor(32, 14, 45, 235))
        p.setBrush(fill)
        p.setPen(QPen(qc(self._accent, 0.46), 1.2))
        p.drawRoundedRect(tile, 18, 18)
        paint_icon(p, self._icon, tile.adjusted(15, 15, -15, -15), self._accent.lighter(122), 1.85)
        p.end()


class PlaceholderPage(QWidget):
    """Clean 'not connected yet' page for a future Aether module."""

    def __init__(
        self,
        *,
        icon: str,
        eyebrow: str,
        title: str,
        description: str,
        accent: str = colors.CYBER,
        badge: str | None = None,
        footnote_text: str | None = None,
        extra: QWidget | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._accent = accent
        outer = QVBoxLayout(self)
        outer.setContentsMargins(44, 34, 44, 24)
        outer.setSpacing(16)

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
        title_label = make_label(title, object_name="pageTitle", text_font=font(30, 700, spacing=-0.3))
        title_label.ensurePolished()
        title_metrics = QFontMetricsF(title_label.font())
        title_label.setFixedHeight(int(title_metrics.height() + 0.999) + 8)
        texts.addWidget(title_label, 0, Qt.AlignmentFlag.AlignLeft)
        texts.addSpacing(8)
        desc = make_label(description, font(14.5, 400), colors.TEXT_SECONDARY, wrap=True)
        desc.setMaximumWidth(620)
        texts.addWidget(desc)
        texts.addSpacing(16)
        if badge:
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
        accent=colors.CYBER,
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
