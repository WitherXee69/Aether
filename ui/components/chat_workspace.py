from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QObject, QPropertyAnimation, Qt, Signal
from PySide6.QtWidgets import QGraphicsOpacityEffect, QStackedWidget, QVBoxLayout, QWidget

from ui.motion import motion
from .aether_core import CoreState
from .chat_conversation import ConversationPage, _Bubble, _NoticeBubble
from .chat_welcome import (
    SUGGESTIONS,
    GradientHeading,
    GreetingBeat,
    Suggestion,
    SuggestionCard,
    WelcomePage,
    _mix,
    _wrapped_lines,
)
from .holo_core import HoloCore
from .message_composer import MessageComposer


class _CoreStateRelay(QObject):
    """Tiny state holder kept for callers that listen to ``workspace.core``."""

    stateChanged = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.state = CoreState.IDLE

    def set_state(self, state: CoreState | str) -> None:
        try:
            resolved = state if isinstance(state, CoreState) else CoreState(str(state).lower())
        except ValueError:
            raise ValueError(f"Unknown Aether Core state: {state!r}") from None
        self.state = resolved
        self.stateChanged.emit(resolved.value)


class ChatWorkspace(QWidget):
    """Owns the welcome / conversation stack and the shared composer."""

    messageSubmitted = Signal(str)
    attachmentRequested = Signal()
    foldersRequested = Signal()
    microphoneRequested = Signal()
    modelSelectorRequested = Signal()
    quickActionTriggered = Signal(str)
    typingStarted = Signal()
    composerFocusChanged = Signal(bool)
    newChatRequested = Signal()
    webSearchToggled = Signal(bool)
    researchToggled = Signal(bool)
    connectAppRequested = Signal()

    MAX_CONTENT_WIDTH = 1040
    COMPOSER_WIDTH = 850

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._in_conversation = False
        self._compact: bool | None = None
        self.core = _CoreStateRelay(self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 0, 32, 26)
        layout.setSpacing(0)
        self._layout = layout

        self.stack = QStackedWidget()
        self.stack.setStyleSheet("QStackedWidget { background: transparent; }")
        self.welcome = WelcomePage()
        self.conversation = ConversationPage()
        self.stack.addWidget(self.welcome)
        self.stack.addWidget(self.conversation)
        layout.addWidget(self.stack, 1)
        layout.addSpacing(10)
        self._composer_gap = layout.itemAt(layout.count() - 1)

        self.composer = MessageComposer()
        # Compatibility alias: the composer's toolbar replaces the old chip row.
        self.chips = self.composer.toolbar
        layout.addWidget(self.composer, 0, Qt.AlignmentFlag.AlignHCenter)

        # Wiring
        self.core.stateChanged.connect(self._apply_core_state)
        self.welcome.suggestionTriggered.connect(self._on_quick_action)
        self.composer.messageSubmitted.connect(self.messageSubmitted)
        self.composer.attachmentRequested.connect(self.attachmentRequested)
        self.composer.foldersRequested.connect(self.foldersRequested)
        self.composer.webSearchToggled.connect(self.webSearchToggled)
        self.composer.researchToggled.connect(self.researchToggled)
        self.composer.connectAppRequested.connect(self.connectAppRequested)
        self.composer.modelSelectorRequested.connect(self.modelSelectorRequested)
        self.composer.microphoneRequested.connect(self.microphoneRequested)
        self.composer.typingStarted.connect(self.typingStarted)
        self.composer.typingPulsed.connect(self._on_typing_pulse)
        self.composer.focusChanged.connect(self.composerFocusChanged)
        self.conversation.newChatRequested.connect(self.newChatRequested)

    # ------------------------------------------------------------------ layout

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._relayout()

    def _relayout(self) -> None:
        width = max(1, self.width())
        side = max(20 if self._compact else 28, (width - self.MAX_CONTENT_WIDTH) // 2)
        self._layout.setContentsMargins(side, 0, side, 16 if self._compact else 26)
        composer_width = min(self.COMPOSER_WIDTH, max(360, width - 2 * side))
        self.composer.setFixedWidth(composer_width)
        self._layout.invalidate()

    def set_compact(self, compact: bool) -> None:
        """Adapt margins, typography and cards to narrower windows."""
        compact = bool(compact)
        if compact == self._compact:
            return
        self._compact = compact
        self.welcome.set_compact(compact)
        self._relayout()
        self.updateGeometry()

    def set_profile(self, companion_name: str, user_name: str) -> None:
        """Apply the companion and user names to greetings and captions."""
        self.welcome.set_profile(companion_name, user_name)
        self.conversation.holo.set_companion_name(companion_name)
        self.conversation.set_profile(companion_name, user_name)
        self.composer.set_companion_name(companion_name)

    # ------------------------------------------------------------------ pages

    def _on_quick_action(self, key: str) -> None:
        self.quickActionTriggered.emit(key)

    def set_core_state(self, state: CoreState | str) -> None:
        self.core.set_state(state)

    def core_state(self) -> CoreState:
        return self.core.state

    def _apply_core_state(self, state: str) -> None:
        self.welcome.holo.set_state(state)
        self.conversation.holo.set_state(state)

    def active_holo(self) -> HoloCore:
        return self.conversation.holo if self._in_conversation else self.welcome.holo

    def _on_typing_pulse(self) -> None:
        self.active_holo().pulse(0.55)

    def in_conversation(self) -> bool:
        return self._in_conversation

    def _fade_in(self, widget: QWidget) -> None:
        if not motion.enabled:
            return
        effect = QGraphicsOpacityEffect(widget)
        effect.setOpacity(0.0)
        widget.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity", widget)
        anim.setDuration(240)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        def _cleanup() -> None:
            if widget.graphicsEffect() is effect:
                widget.setGraphicsEffect(None)

        anim.finished.connect(_cleanup)
        anim.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)

    def enter_conversation(self) -> None:
        if self._in_conversation:
            return
        self._in_conversation = True
        self.stack.setCurrentWidget(self.conversation)
        self._fade_in(self.conversation)

    def enter_welcome(self) -> None:
        if not self._in_conversation:
            return
        self._in_conversation = False
        self.stack.setCurrentWidget(self.welcome)
        self._fade_in(self.welcome)

    def add_user_message(self, text: str) -> None:
        self.enter_conversation()
        self.conversation.add_user_message(text)

    def add_assistant_message(self, text: str) -> None:
        """Display a reply supplied by a future backend through ``responseReady``."""
        self.enter_conversation()
        self.conversation.holo.pulse(0.9)
        self.conversation.add_assistant_message(text)

    def show_placeholder_notice(self) -> None:
        self.conversation.show_placeholder_notice()

    def start_new_chat(self) -> None:
        self.conversation.reset()
        self.enter_welcome()
        self.composer.focus_input()

    # ---------------------------------------------------------------- helpers

    def insert_prompt(self, text: str) -> None:
        """Replace the draft with a starter prompt and focus the input."""
        self.composer.insert_text(text)

    def show_welcome(self) -> None:
        self.stack.setCurrentWidget(self.welcome)
