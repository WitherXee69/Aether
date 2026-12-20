from __future__ import annotations

from PySide6.QtCore import QObject, Signal


class AetherBackend(QObject):
    """No-op backend used by the preview build."""

    #: Emitted when the interface hands a message to the backend.
    messageReceived = Signal(str)
    #: Wire-up exists: emit a generated reply and it is shown as an assistant bubble.
    responseReady = Signal(str)
    #: Wire-up exists: shown as the status text in the title bar.
    statusChanged = Signal(str)

    def is_connected(self) -> bool:
        return False

    def submit_message(self, text: str) -> bool:
        """Record the submitted text; returns False because no engine is attached."""
        self.messageReceived.emit(text)
        return False

    def submit_quick_action(self, key: str) -> None:
        """Reserved hook for future quick actions handled by the backend."""
