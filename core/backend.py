"""Placeholder bridge between the interface and a future Aether backend.

The UI only talks to this object.  The preview implementation intentionally
does **not** generate responses, call external services or store data; it
exists so a real conversation engine can be dropped in later without touching
the widgets.

Expected future contract
------------------------
* ``submit_message(text)`` accepts a user message and returns ``True`` when a
  response will be delivered asynchronously through :attr:`responseReady`.
* Returning ``False`` tells the UI that no backend is attached, so it can show
  an honest placeholder instead of a fabricated reply.
* :attr:`statusChanged` updates the status text in the title bar, and
  :attr:`responseReady` appends an assistant bubble to the open conversation.
"""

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
