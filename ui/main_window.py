from __future__ import annotations

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRectF,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFontMetricsF,
    QGuiApplication,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
    QShortcut,
)
from PySide6.QtWidgets import (
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ui.controller import AetherController
from ui.greeting import DEFAULT_COMPANION_NAME, names_from_profile
from version import __version__
from .components.aether_core import CoreState
from .components.chat_workspace import ChatWorkspace
from .components.notifications import NotificationCenter
from .components.pages import (
    build_memory_page,
    build_permissions_page,
    build_tools_page,
)
from .components.settings_page import SettingsPage
from .components.sidebar import Sidebar
from .components.top_bar import TopBar
from .components.window_shell import WindowShell
from .icons import paint_icon
from .motion import dur, motion
from .painting import clear_translucent, qc
from .styles.theme import font

WINDOW_MARGIN = 10
WINDOW_RADIUS = 20.0
TARGET_SIZE = (1536, 960)
MINIMUM_SIZE = (1220, 800)
COMPACT_BREAKPOINT = 1400


class Toast(QWidget):
    """Transient pill-shaped notice shown above the composer."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setFixedHeight(42)
        self.setFixedWidth(320)
        self._text = ""
        self._opacity = 0.0
        self._anchor: QWidget | None = None
        self.hide()

        self._fade = QVariantAnimation(self)
        self._fade.valueChanged.connect(self._on_fade)
        self._fade.finished.connect(self._on_fade_finished)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fade_out)

    def _on_fade(self, value) -> None:
        self._opacity = float(value)
        self.update()

    def _on_fade_finished(self) -> None:
        if self._opacity <= 0.01:
            self.hide()

    def show_message(self, text: str, anchor: QWidget | None = None) -> None:
        self._anchor = anchor
        max_width = 560
        if anchor is not None:
            max_width = max(240, min(560, anchor.width() - 36))
        text_font = font(13, 500)
        fm = QFontMetricsF(text_font)
        available = max_width - 26 - 18 - 9 - 24
        self._text = fm.elidedText(text, Qt.TextElideMode.ElideRight, available)
        width = int(26 + 18 + 9 + fm.horizontalAdvance(self._text) + 24)
        self.setFixedWidth(max(200, min(max_width, width)))
        self.reposition()
        self.raise_()
        self.show()

        self._timer.stop()
        self._fade.stop()
        ms = dur(180)
        if ms == 0:
            self._opacity = 1.0
            self.update()
        else:
            self._fade.setDuration(ms)
            self._fade.setStartValue(self._opacity)
            self._fade.setEndValue(1.0)
            self._fade.start()
        self._timer.start(3400)

    def _fade_out(self) -> None:
        self._fade.stop()
        ms = dur(260)
        if ms == 0:
            self._opacity = 0.0
            self.update()
            self.hide()
            return
        self._fade.setDuration(ms)
        self._fade.setStartValue(self._opacity)
        self._fade.setEndValue(0.0)
        self._fade.start()

    def reposition(self) -> None:
        parent = self.parentWidget()
        if parent is None or self._anchor is None:
            return
        origin = self._anchor.mapTo(parent, QPoint(0, 0))
        x = origin.x() + (self._anchor.width() - self.width()) // 2
        y = origin.y() + self._anchor.height() - self.height() - 176
        x = max(10, min(parent.width() - self.width() - 10, x))
        y = max(10, min(parent.height() - self.height() - 10, y))
        self.move(x, y)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        p.setOpacity(self._opacity)
        w, h = float(self.width()), float(self.height())
        rect = QRectF(1.0, 1.0, w - 2.0, h - 2.0)
        radius = rect.height() / 2.0

        p.setPen(QPen(QColor(255, 111, 174, 54), 7.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect.adjusted(1.5, 1.5, -1.5, -1.5), radius, radius)

        fill = QColor(32, 14, 44, 246)
        p.setBrush(fill)
        p.setPen(QPen(QColor(255, 172, 214, 126), 1.1))
        p.drawRoundedRect(rect, radius, radius)

        c = QPointF(26.0, h / 2.0)
        halo = QRadialGradient(c, 16)
        halo.setColorAt(0.0, QColor(95, 231, 224, 70))
        halo.setColorAt(1.0, QColor(95, 231, 224, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(c, 16, 16)
        paint_icon(p, "info", QRectF(17, h / 2.0 - 9, 18, 18), QColor("#A9F5F0"), 1.9)

        p.setFont(font(13, 500))
        p.setPen(QColor("#FFF1F8"))
        p.drawText(QRectF(44, 0, w - 44 - 16, h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self._text)
        p.end()


class MainWindow(QWidget):
    """Frameless Aether window: icon rail, canvas and anchored composer."""

    def __init__(
        self,
        controller: AetherController | None = None,
        parent: QWidget | None = None,
        *,
        profile: dict | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Aether")
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setMinimumSize(*MINIMUM_SIZE)

        self.controller = controller or AetherController(parent=self)
        self.profile: dict | None = dict(profile) if isinstance(profile, dict) else None
        self._core_state = CoreState.IDLE
        self._intro_played = False
        self._compact_mode: bool | None = None
        self._intro_anims: list[QPropertyAnimation] = []

        self._core_reset_timer = QTimer(self)
        self._core_reset_timer.setSingleShot(True)
        self._core_reset_timer.timeout.connect(self._on_think_finished)

        self._build_ui()
        self._connect_signals()
        if self.profile is not None:
            self.apply_profile(self.profile)
        self._sync_window_state()
        self._initial_geometry()

        self._new_chat_shortcut = QShortcut(QKeySequence("Ctrl+N"), self)
        self._new_chat_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self._new_chat_shortcut.activated.connect(self._on_new_chat)

    # ------------------------------------------------------------------ build

    def _build_ui(self) -> None:
        self.root_layout = QVBoxLayout(self)
        self.root_layout.setContentsMargins(WINDOW_MARGIN, WINDOW_MARGIN, WINDOW_MARGIN, WINDOW_MARGIN)
        self.root_layout.setSpacing(0)

        self.shell = WindowShell(self, radius=WINDOW_RADIUS)
        self.root_layout.addWidget(self.shell)

        shell_layout = QHBoxLayout(self.shell)
        shell_layout.setContentsMargins(0, 0, 0, 0)
        shell_layout.setSpacing(0)

        self.sidebar = Sidebar()
        shell_layout.addWidget(self.sidebar)

        right = QWidget()
        right.setObjectName("mainPane")
        right.setStyleSheet("QWidget#mainPane { background: transparent; }")
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        self.top_bar = TopBar()
        right_layout.addWidget(self.top_bar)

        self.pages = QStackedWidget()
        self.pages.setStyleSheet("QStackedWidget { background: transparent; }")

        self.workspace = ChatWorkspace()
        self.settings_page = SettingsPage(controller=self.controller, profile=self.profile)
        self._page_widgets: dict[str, QWidget] = {
            "chat": self.workspace,
            "tools": build_tools_page(),
            "memory": build_memory_page(),
            "permissions": build_permissions_page(),
            "settings": self.settings_page,
        }
        for page in self._page_widgets.values():
            self.pages.addWidget(page)

        right_layout.addWidget(self.pages, 1)
        shell_layout.addWidget(right, 1)

        self.toast = Toast(self.shell)
        self.notifications = NotificationCenter(self.shell)

    def _connect_signals(self) -> None:
        # Window chrome
        self.top_bar.minimizeRequested.connect(self.showMinimized)
        self.top_bar.maximizeRequested.connect(self._toggle_maximize)
        self.top_bar.closeRequested.connect(self.close)

        # Sidebar
        self.sidebar.navigationChanged.connect(self._on_navigation)
        self.sidebar.profileClicked.connect(lambda: self._toast("Profile switching isn't available in this preview."))
        self.sidebar.infoClicked.connect(self._on_info_clicked)

        # Workspace & composer
        ws = self.workspace
        ws.messageSubmitted.connect(self._on_message_submitted)
        ws.attachmentRequested.connect(lambda: self._toast("File attachments aren't connected in this preview."))
        ws.foldersRequested.connect(lambda: self._toast("Folder context isn't connected in this preview."))
        ws.modelSelectorRequested.connect(
            lambda: self._toast("Model switching isn't connected yet \u2014 Sakura-1 is a preview label.")
        )
        ws.microphoneRequested.connect(lambda: self._toast("Voice input isn't connected in this preview."))
        ws.quickActionTriggered.connect(self._on_quick_action)
        ws.typingStarted.connect(self._on_typing)
        ws.composerFocusChanged.connect(self._on_composer_focus)
        ws.newChatRequested.connect(self._on_new_chat)
        ws.core.stateChanged.connect(self._on_core_state_changed)
        ws.connectAppRequested.connect(lambda: self._toast("App connections aren't available in this preview."))

        # Global preferences & controller hooks
        motion.enabledChanged.connect(self._on_motion_changed)
        self.controller.statusChanged.connect(self.top_bar.set_status)
        self.controller.responseReady.connect(self._on_controller_response)
        self.controller.coreStateChanged.connect(self._on_controller_core_state)
        self.controller.profileChanged.connect(self._on_controller_profile_changed)
        self.controller.profileSaved.connect(self._on_controller_profile_saved)
        self.controller.notification.connect(self.notifications.notify)

    def apply_profile(self, profile: dict | None) -> None:
        if not isinstance(profile, dict):
            return
        self.profile = dict(profile)
        companion_name, user_name = names_from_profile(self.profile)
        self.setWindowTitle(companion_name)
        self.sidebar.set_companion_name(companion_name)
        self.workspace.set_profile(companion_name, user_name)
        self.settings_page.set_profile(self.profile)

    def _on_controller_profile_changed(self, profile: dict) -> None:
        if isinstance(profile, dict):
            self.apply_profile(profile)

    def _on_controller_profile_saved(self, ok: bool, message: str) -> None:
        if message:
            self.top_bar.set_status(message)

    def _initial_geometry(self) -> None:
        screen = QGuiApplication.primaryScreen()
        available = screen.availableGeometry() if screen is not None else None
        width, height = TARGET_SIZE
        if available is not None:
            width = min(width, available.width())
            height = min(height, available.height())
        width = max(width, MINIMUM_SIZE[0])
        height = max(height, MINIMUM_SIZE[1])
        self.resize(width, height)
        self._apply_responsive(width)
        if available is not None:
            self.move(
                available.x() + max(0, (available.width() - width) // 2),
                available.y() + max(0, (available.height() - height) // 2),
            )

    def _apply_responsive(self, width: int) -> None:
        """Switch the welcome hero and cards between full and compact density."""
        compact = width < COMPACT_BREAKPOINT
        if compact == self._compact_mode:
            return
        self._compact_mode = compact
        self.workspace.set_compact(compact)

    def is_compact_layout(self) -> bool:
        return bool(self._compact_mode)

    # ------------------------------------------------------------- navigation

    def _on_navigation(self, key: str) -> None:
        page = self._page_widgets.get(key)
        if page is None or self.pages.currentWidget() is page:
            return
        self.pages.setCurrentWidget(page)
        self._fade_in_widget(page)
        if key == "chat":
            # Switching pages makes Qt focus the composer automatically; let go
            # of it so the core rests idle until the user actually engages.
            QTimer.singleShot(0, self._release_auto_focus)

    def _release_auto_focus(self) -> None:
        """Drop focus that Qt handed to the composer on show / page switch."""
        inp = self.workspace.composer.input
        if inp.hasFocus() and not self.workspace.in_conversation():
            inp.clearFocus()

    def _fade_in_widget(self, widget: QWidget) -> None:
        if not motion.enabled:
            return
        effect = QGraphicsOpacityEffect(widget)
        effect.setOpacity(0.0)
        widget.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity", widget)
        anim.setDuration(230)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        def _cleanup() -> None:
            if widget.graphicsEffect() is effect:
                widget.setGraphicsEffect(None)

        anim.finished.connect(_cleanup)
        anim.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)

    def navigate_to(self, key: str) -> None:
        """Programmatically activate a sidebar section."""
        self.sidebar.set_active(key)
        self._on_navigation(key)

    # ------------------------------------------------------- Aether Core flow

    def set_core_state(self, state: CoreState | str) -> None:
        """Public control over the Aether Core visual state.

        Accepts a :class:`CoreState` or one of ``"idle"``, ``"listening"``,
        ``"thinking"`` or ``"executing"``.  The controller can also drive this
        through ``coreStateChanged``; it mirrors the state onto both the
        welcome core and the compact conversation core.
        """
        try:
            resolved = state if isinstance(state, CoreState) else CoreState(str(state).lower())
        except ValueError:
            raise ValueError(f"Unknown Aether Core state: {state!r}") from None
        self._core_reset_timer.stop()
        self._set_core_state(resolved)

    @property
    def core_state(self) -> CoreState:
        return self._core_state

    def _set_core_state(self, state: CoreState) -> None:
        self._core_state = state
        self.workspace.set_core_state(state)

    def _on_core_state_changed(self, state: str) -> None:
        """Track direct changes made through the core's ``state`` property."""
        try:
            self._core_state = CoreState(state)
        except ValueError:
            return

    def _on_message_submitted(self, text: str) -> None:
        self._core_reset_timer.stop()
        self.workspace.add_user_message(text)
        self.set_core_state(CoreState.THINKING)
        try:
            handled = bool(self.controller.submit_message(text))
        except Exception:  # noqa: BLE001
            handled = False
            self.top_bar.set_status("Backend failed to accept the message.")
        if handled:
            # A real engine accepted the message; it replies asynchronously
            # through ``controller.responseReady``.
            return
        # Without an attached conversation engine, show an honest notice and a
        # short "thinking" beat, then return to idle.  No reply is fabricated.
        self.workspace.show_placeholder_notice()
        self._core_reset_timer.start(1400)

    def _on_controller_response(self, text: str) -> None:
        """Render a reply emitted by the backend engine."""
        self._core_reset_timer.stop()
        self.workspace.add_assistant_message(text)
        self._set_core_state(CoreState.IDLE)

    def _on_controller_core_state(self, state: str) -> None:
        try:
            self.set_core_state(state)
        except ValueError:
            return

    def _on_think_finished(self) -> None:
        if self._core_state == CoreState.THINKING:
            self._set_core_state(CoreState.IDLE)

    def _on_typing(self) -> None:
        if self._core_state != CoreState.THINKING:
            self._set_core_state(CoreState.LISTENING)

    def _on_composer_focus(self, focused: bool) -> None:
        if focused:
            # A composer focus bounce while waiting for a reply must not cancel
            # the "thinking" beat.
            if self._core_state == CoreState.THINKING:
                return
            self._core_reset_timer.stop()
            self._set_core_state(CoreState.LISTENING)
        elif not self._core_reset_timer.isActive() and self._core_state in (CoreState.LISTENING, CoreState.THINKING):
            self._set_core_state(CoreState.IDLE)

    def _on_quick_action(self, key: str) -> None:
        _label, prompt = self.workspace.welcome.starter_prompt(key)
        if not prompt:
            return
        self.controller.submit_quick_action(key)
        self.workspace.insert_prompt(prompt)

    def _on_new_chat(self) -> None:
        self._core_reset_timer.stop()
        self.workspace.start_new_chat()
        # New chat focuses the composer, so the core listens for the new prompt.
        focused = self.workspace.composer.input.hasFocus()
        self._set_core_state(CoreState.LISTENING if focused else CoreState.IDLE)

    def _on_motion_changed(self, enabled: bool) -> None:
        if not enabled:
            self._core_reset_timer.stop()
            if self._core_state == CoreState.THINKING:
                self._set_core_state(CoreState.IDLE)
            self.toast.reposition()

    # ---------------------------------------------------------------- window

    def _toggle_maximize(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def _sync_window_state(self) -> None:
        maximized = self.isMaximized()
        margin = 0 if maximized else WINDOW_MARGIN
        self.root_layout.setContentsMargins(margin, margin, margin, margin)
        radius = 0.0 if maximized else WINDOW_RADIUS
        self.shell.set_radius(radius)
        self.sidebar.set_corner_radius(radius)
        self.top_bar.set_maximized(maximized)
        self.update()

    def changeEvent(self, event) -> None:  # noqa: N802
        if event.type() == QEvent.Type.WindowStateChange:
            self._sync_window_state()
        super().changeEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        """Soft sakura halo in the transparent margin around the rounded shell."""
        p = QPainter(self)
        clear_translucent(p, QRectF(self.rect()))
        margin = self.root_layout.contentsMargins().left()
        if margin > 0:
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            rect = QRectF(margin, margin, self.width() - 2 * margin, self.height() - 2 * margin)
            p.setBrush(Qt.BrushStyle.NoBrush)
            for spread, alpha in ((16.0, 5), (10.0, 9), (5.0, 17)):
                p.setPen(
                    QPen(
                        QColor(255, 111, 174, alpha),
                        spread,
                        Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap,
                        Qt.PenJoinStyle.RoundJoin,
                    )
                )
                p.drawRoundedRect(rect, WINDOW_RADIUS, WINDOW_RADIUS)
        p.end()

    def _edges_at(self, pos: QPoint) -> Qt.Edge | None:
        if self.isMaximized():
            return None
        grip = 7
        rect = self.rect()
        edges = Qt.Edge(0)
        if pos.x() <= grip:
            edges |= Qt.Edge.LeftEdge
        if pos.x() >= rect.width() - grip:
            edges |= Qt.Edge.RightEdge
        if pos.y() <= grip:
            edges |= Qt.Edge.TopEdge
        if pos.y() >= rect.height() - grip:
            edges |= Qt.Edge.BottomEdge
        return edges if edges else None

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            edges = self._edges_at(event.position().toPoint())
            if edges:
                handle = self.windowHandle()
                if handle is not None and handle.startSystemResize(edges):
                    event.accept()
                    return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        edges = self._edges_at(event.position().toPoint())
        cursor = Qt.CursorShape.ArrowCursor
        if edges:
            left = bool(edges & Qt.Edge.LeftEdge)
            right = bool(edges & Qt.Edge.RightEdge)
            top = bool(edges & Qt.Edge.TopEdge)
            bottom = bool(edges & Qt.Edge.BottomEdge)
            if (left and top) or (right and bottom):
                cursor = Qt.CursorShape.SizeFDiagCursor
            elif (right and top) or (left and bottom):
                cursor = Qt.CursorShape.SizeBDiagCursor
            elif left or right:
                cursor = Qt.CursorShape.SizeHorCursor
            elif top or bottom:
                cursor = Qt.CursorShape.SizeVerCursor
        self.setCursor(cursor)
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.unsetCursor()
        super().leaveEvent(event)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._apply_responsive(event.size().width())
        if hasattr(self, "toast"):
            self.toast.reposition()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if not self._intro_played:
            self._intro_played = True
            self._play_intro()
            # Qt focuses the first focusable widget (the composer) on first
            # show; release it so the core rests in its idle state.
            QTimer.singleShot(0, self._release_auto_focus)

    def _play_intro(self) -> None:
        """Staggered fade-in for the welcome suggestion cards."""
        if not motion.enabled:
            return
        cards = tuple(self.workspace.welcome.cards_list)
        for index, card in enumerate(cards):
            effect = QGraphicsOpacityEffect(card)
            effect.setOpacity(0.0)
            card.setGraphicsEffect(effect)
            anim = QPropertyAnimation(effect, b"opacity", self)
            anim.setDuration(420)
            anim.setStartValue(0.0)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)

            def _cleanup(target=card, fx=effect) -> None:
                if target.graphicsEffect() is fx:
                    target.setGraphicsEffect(None)

            anim.finished.connect(_cleanup)
            self._intro_anims.append(anim)
            QTimer.singleShot(140 + index * 110, lambda a=anim: a.start())

    def _toast(self, text: str) -> None:
        self.toast.show_message(text, self.workspace)

    def _on_info_clicked(self) -> None:
        companion, _user_name = names_from_profile(self.profile) if self.profile is not None else (DEFAULT_COMPANION_NAME, "")
        connected = self.controller.is_connected()
        state = "backend attached" if connected else "backend not connected"
        self._toast(f"{companion} v{__version__} \u00b7 UI preview \u00b7 {state}.")
