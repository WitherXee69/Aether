"""Global motion preference.

All animated components ask :func:`dur` for their durations, which returns 0
when the user has turned interface animations off.  The Aether Core reads
``motion.enabled`` directly so it can stop its timer entirely.
"""

from __future__ import annotations

from PySide6.QtCore import QObject, Property, Signal


class _Motion(QObject):
    enabledChanged = Signal(bool)

    def __init__(self) -> None:
        super().__init__()
        self._enabled = True

    def is_enabled(self) -> bool:
        return self._enabled

    def set_enabled(self, enabled: bool) -> None:
        enabled = bool(enabled)
        if enabled == self._enabled:
            return
        self._enabled = enabled
        self.enabledChanged.emit(enabled)

    enabled = Property(bool, is_enabled, set_enabled, notify=enabledChanged)


motion = _Motion()


def dur(milliseconds: int) -> int:
    """Return a duration that collapses to zero when motion is disabled."""
    return milliseconds if motion.enabled else 0
