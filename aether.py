from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import QApplication

from core.API.resolver import Resolver
from core.context import Context
from core.engine import Engine
from core.security.credential_manager.credential_manager import CredentialManager
from version import __version__
from ui.controller import AetherController
from ui.main_window import MainWindow
from ui.onboarding import OnboardingWindow
from ui.painting import draw_aether_mark
from ui.splash import SplashScreen
from ui.styles.theme import apply_theme


def build_app_icon(size: int = 256) -> QIcon:
    """Render the Aether sigil into a multi-resolution window icon."""
    icon = QIcon()
    for px in (256, 128, 64, 48, 32, 24):
        pm = QPixmap(px, px)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        s = float(px)

        bg = QPainterPath()
        bg.addRoundedRect(QRectF(s * 0.04, s * 0.04, s * 0.92, s * 0.92), s * 0.24, s * 0.24)
        fill = QLinearGradient(0, 0, s, s)
        fill.setColorAt(0.0, QColor("#3A1648"))
        fill.setColorAt(0.5, QColor("#1D0B2A"))
        fill.setColorAt(1.0, QColor("#0B0412"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fill)
        p.drawPath(bg)

        p.save()
        p.setClipPath(bg)
        halo = QRadialGradient(QPointF(s * 0.52, s * 0.44), s * 0.52)
        halo.setColorAt(0.0, QColor(255, 111, 174, 112))
        halo.setColorAt(1.0, QColor(255, 111, 174, 0))
        p.setBrush(halo)
        p.drawPath(bg)
        teal = QRadialGradient(QPointF(s * 0.14, s * 0.9), s * 0.52)
        teal.setColorAt(0.0, QColor(72, 224, 218, 72))
        teal.setColorAt(1.0, QColor(72, 224, 218, 0))
        p.setBrush(teal)
        p.drawPath(bg)
        p.restore()

        mark = s * 0.84
        draw_aether_mark(
            p,
            QRectF((s - mark) / 2.0, (s - mark) / 2.0, mark, mark),
            glow=True,
            glow_strength=1.0,
        )

        border = QLinearGradient(0.0, 0.0, s, s)
        border.setColorAt(0.0, QColor(255, 206, 230, 150))
        border.setColorAt(0.5, QColor(170, 110, 210, 84))
        border.setColorAt(1.0, QColor(104, 230, 224, 132))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(border, max(1.0, s * 0.014)))
        p.drawPath(bg)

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


def _build_engine() -> Engine:
    """Create the preview engine with the backend model resolver attached."""
    context = Context()
    try:
        CredentialManager(context).get_APIs()
    except Exception:  # noqa: BLE001
        pass
    resolver = Resolver(context)
    try:
        resolver.resolve_API_runtime()
    except Exception:  # noqa: BLE001
        pass
    return Engine(resolver=resolver, context=context)


def main() -> int:
    app = create_application()
    engine = _build_engine()
    controller = AetherController(engine=engine, parent=app)
    profile = controller.get_profile()
    splash = SplashScreen(controller, profile)
    onboarding: OnboardingWindow | None = None
    window: MainWindow | None = None

    def open_workspace(active_profile: dict) -> None:
        nonlocal window
        if window is None:
            window = MainWindow(controller=controller, profile=active_profile)
            window.show()
            window.raise_()
            window.activateWindow()
            return
        window.apply_profile(active_profile)
        window.show()
        window.raise_()
        window.activateWindow()

    def start_setup() -> None:
        nonlocal onboarding
        onboarding = OnboardingWindow(controller, profile)

        def _finished(result: dict) -> None:
            active_profile = result if isinstance(result, dict) else profile
            if onboarding is not None:
                onboarding.close()
                onboarding.deleteLater()
            open_workspace(active_profile)
            if isinstance(result, dict):
                controller.save_profile(result)

        def _cancelled() -> None:
            if onboarding is not None:
                onboarding.close()
            app.quit()

        onboarding.finished.connect(_finished)
        onboarding.cancelled.connect(_cancelled)
        onboarding.show()
        onboarding.raise_()
        onboarding.activateWindow()

    def _after_splash() -> None:
        splash.close()
        splash.deleteLater()
        if not bool(profile.get("onboarding_complete", False)):
            start_setup()
        else:
            open_workspace(profile)

    splash.finished.connect(_after_splash)
    splash.show()
    splash.begin()

    app.aboutToQuit.connect(controller.shutdown)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
