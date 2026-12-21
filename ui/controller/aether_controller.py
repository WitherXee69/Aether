from __future__ import annotations

from typing import Any

from PySide6.QtCore import QObject, Signal

from core.engine import Engine


class AetherController(QObject):
    """Single seam connecting the desktop UI and the backend engine."""

    bootStarted = Signal()
    bootStep = Signal(str, str, str, str)
    bootFinished = Signal(bool, str)
    profileChanged = Signal(dict)
    providersChanged = Signal(list)
    profileSaved = Signal(bool, str)
    providerTestFinished = Signal(str, bool, str)
    messageReceived = Signal(str)
    responseReady = Signal(str)
    statusChanged = Signal(str)
    coreStateChanged = Signal(str)

    def __init__(self, engine: Engine | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        if engine is None:
            engine = Engine(self)
        elif engine.parent() is None:
            engine.setParent(self)
        self.engine = engine
        self.engine.bootStarted.connect(self.bootStarted)
        self.engine.bootStep.connect(self.bootStep)
        self.engine.bootFinished.connect(self.bootFinished)
        self.engine.profileChanged.connect(self.profileChanged)
        self.engine.providersChanged.connect(self.providersChanged)
        self.engine.profileSaved.connect(self.profileSaved)
        self.engine.providerTestFinished.connect(self.providerTestFinished)
        self.engine.messageReceived.connect(self.messageReceived)
        self.engine.responseReady.connect(self.responseReady)
        self.engine.statusChanged.connect(self.statusChanged)
        self.engine.coreStateChanged.connect(self.coreStateChanged)

    def is_connected(self) -> bool:
        try:
            return bool(self.engine.is_connected())
        except Exception:  # noqa: BLE001
            return False

    def get_profile(self) -> dict[str, Any]:
        try:
            profile = self.engine.get_profile()
        except Exception:  # noqa: BLE001
            return {}
        return dict(profile) if isinstance(profile, dict) else {}

    def get_providers(self) -> list[dict[str, Any]]:
        try:
            providers = self.engine.get_providers()
        except Exception:  # noqa: BLE001
            return []
        if not isinstance(providers, (list, tuple)):
            return []
        return [dict(item) for item in providers if isinstance(item, dict)]

    def save_profile(self, profile: dict[str, Any]) -> None:
        try:
            self.engine.save_profile(dict(profile))
        except Exception as exc:  # noqa: BLE001
            self.profileSaved.emit(False, f"Backend failed to save profile: {exc}")

    def start_boot(self) -> None:
        try:
            self.engine.start_boot()
        except Exception as exc:  # noqa: BLE001
            self.bootFinished.emit(False, f"Backend failed to start \u00b7 {exc}")

    def test_provider(self, provider_id: str, config: dict[str, Any]) -> None:
        try:
            self.engine.test_provider(provider_id, dict(config))
        except Exception as exc:  # noqa: BLE001
            self.providerTestFinished.emit(provider_id, False, f"Backend test failed: {exc}")

    def submit_message(self, text: str) -> bool:
        try:
            return bool(self.engine.submit_message(text))
        except Exception:  # noqa: BLE001
            return False

    def submit_quick_action(self, key: str) -> None:
        try:
            self.engine.submit_quick_action(key)
        except Exception:  # noqa: BLE001
            return None

    def shutdown(self) -> None:
        try:
            self.engine.shutdown()
        except Exception:  # noqa: BLE001
            return None
