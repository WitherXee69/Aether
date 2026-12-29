from __future__ import annotations
from typing import Callable

class Notifier:
    """Simple shared notification bus for backend and UI code."""
    def __init__(self) -> None:
        self._listeners: list[Callable[[str, str], None]] = []

    def subscribe(self, listener: Callable[[str, str], None]) -> Callable[[], None]:
        if listener not in self._listeners:
            self._listeners.append(listener)

        def unsubscribe() -> None:
            try:
                self._listeners.remove(listener)
            except ValueError:
                pass

        return unsubscribe

    def notify(self, level: str = "info", message: str = "") -> None:
        text = " ".join(str(message or "").split())
        if not text:
            return
        kind = str(level or "info")
        for listener in list(self._listeners):
            try:
                listener(kind, text)
            except Exception:
                pass

    def info(self, message: str) -> None:
        self.notify("info", message)

    def success(self, message: str) -> None:
        self.notify("success", message)

    def warning(self, message: str) -> None:
        self.notify("warning", message)

    def error(self, message: str) -> None:
        self.notify("error", message)


notifier = Notifier()
