"""Project Aether — application entry point.

Run from the project folder::

    python main.py
    python -m main

Or, from the folder that contains the project::

    python -m Aether
"""

from __future__ import annotations

import sys
from pathlib import Path

# The project folder is the import root for ``main``, ``version``, ``core`` and
# ``ui``.  Make sure it is on sys.path even when imported as ``Aether.main``.
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import QApplication

from version import __version__
from ui.main_window import MainWindow
from ui.styles.theme import apply_theme


def build_app_icon(size: int = 256) -> QIcon:
    """Render the Aether mark into a multi-resolution window icon."""
    icon = QIcon()
    for px in (256, 128, 64, 48, 32, 24):
        pm = QPixmap(px, px)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        s = float(px)

        bg = QPainterPath()
        bg.addRoundedRect(QRectF(s * 0.04, s * 0.04, s * 0.92, s * 0.92), s * 0.22, s * 0.22)
        fill = QLinearGradient(0, 0, 0, s)
        fill.setColorAt(0.0, QColor("#14233D"))
        fill.setColorAt(1.0, QColor("#080E1A"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fill)
        p.drawPath(bg)

        halo = QRadialGradient(QPointF(s * 0.5, s * 0.46), s * 0.55)
        halo.setColorAt(0.0, QColor(0, 200, 255, 90))
        halo.setColorAt(1.0, QColor(0, 200, 255, 0))
        p.setBrush(halo)
        p.drawPath(bg)

        outer = QPainterPath()
        outer.moveTo(s * 0.20, s * 0.80)
        outer.lineTo(s * 0.5, s * 0.16)
        outer.lineTo(s * 0.80, s * 0.80)
        inner = QPainterPath()
        inner.moveTo(s * 0.345, s * 0.80)
        inner.lineTo(s * 0.5, s * 0.50)
        inner.lineTo(s * 0.655, s * 0.80)
        grad = QLinearGradient(0, s * 0.15, 0, s * 0.82)
        grad.setColorAt(0.0, QColor("#A6F3FF"))
        grad.setColorAt(0.45, QColor("#2FD0FF"))
        grad.setColorAt(1.0, QColor("#2F78FF"))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(grad, s * 0.095, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(outer)
        p.setPen(QPen(QColor("#8FE9FF"), s * 0.075, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(inner)
        p.setPen(QPen(QColor(190, 240, 255, 230), s * 0.055, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(s * 0.405, s * 0.705), QPointF(s * 0.595, s * 0.705))
        p.end()
        icon.addPixmap(pm)
    return icon


def create_application(argv: list[str] | None = None) -> QApplication:
    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName("Aether")
    app.setApplicationDisplayName("Aether")
    app.setOrganizationName("Withering Studios")
    app.setApplicationVersion(__version__)
    apply_theme(app)
    app.setWindowIcon(build_app_icon())
    return app


def main() -> int:
    app = create_application()
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
