from __future__ import annotations

import copy
from typing import Any

from PySide6.QtCore import QObject, QTimer, Signal

STANDARD_BOOT_STEPS: tuple[tuple[str, str, str], ...] = (
    ("memory", "Memory modules", "Scanning memory modules\u2026"),
    ("history", "Conversation history", "Looking for conversation history\u2026"),
    ("personality", "Personality modules", "Loading personality modules\u2026"),
)

BOOT_STEP_STATES: tuple[str, ...] = ("pending", "checking", "ready", "warning", "offline", "error")

_PREVIEW_PROFILE: dict[str, Any] = {
    "companion_name": "Aether",
    "user_name": "Wither",
    "onboarding_complete": False,
    "provider": None,
}

_PREVIEW_PROVIDERS: tuple[dict[str, Any], ...] = (
    {
        "id": "openai",
        "label": "OpenAI",
        "hint": "Official OpenAI API for GPT models.",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "key_placeholder": "sk-...",
        "requires_key": True,
    },
    {
        "id": "anthropic",
        "label": "Anthropic",
        "hint": "Claude models through the Anthropic API.",
        "base_url": "https://api.anthropic.com/v1",
        "model": "claude-3-5-haiku-latest",
        "key_placeholder": "sk-ant-...",
        "requires_key": True,
    },
    {
        "id": "google",
        "label": "Google Gemini",
        "hint": "Gemini models through Google AI Studio.",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "model": "gemini-2.0-flash",
        "key_placeholder": "AIza...",
        "requires_key": True,
    },
    {
        "id": "openrouter",
        "label": "OpenRouter",
        "hint": "One API key for many hosted models.",
        "base_url": "https://openrouter.ai/api/v1",
        "model": "openai/gpt-4o-mini",
        "key_placeholder": "sk-or-...",
        "requires_key": True,
    },
    {
        "id": "ollama",
        "label": "Ollama (local)",
        "hint": "Local Ollama runtime; no API key needed.",
        "base_url": "http://localhost:11434/v1",
        "model": "llama3.2",
        "key_placeholder": "No key needed for local Ollama",
        "requires_key": False,
    },
    {
        "id": "custom",
        "label": "Custom endpoint",
        "hint": "Any OpenAI-compatible endpoint.",
        "base_url": "https://api.example.com/v1",
        "model": "",
        "key_placeholder": "Optional API key",
        "requires_key": True,
    },
)


def _clean_profile(profile: dict[str, Any] | None) -> dict[str, Any]:
    data = profile if isinstance(profile, dict) else {}
    raw_provider = data.get("provider")
    provider = None
    if isinstance(raw_provider, dict):
        provider_id = str(raw_provider.get("id") or "").strip()
        if provider_id:
            provider = {
                "id": provider_id,
                "label": str(raw_provider.get("label") or provider_id).strip(),
                "base_url": str(raw_provider.get("base_url") or "").strip(),
                "model": str(raw_provider.get("model") or "").strip(),
            }
    return {
        "companion_name": str(data.get("companion_name") or "Aether").strip() or "Aether",
        "user_name": str(data.get("user_name") or "Wither").strip() or "Wither",
        "onboarding_complete": bool(data.get("onboarding_complete", False)),
        "provider": provider,
    }


class Engine(QObject):
    """Backend engine implementing the socket surface.

    The current implementation is an honest preview engine: it keeps setup in
    memory for this session only and never claims that a real provider, memory
    or history service is attached. Replace or extend its internals with your
    own handlers as you build the real backend.
    """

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

    _PREVIEW_BOOT_SCRIPT: tuple[tuple[int, str | None, str, str], ...] = (
        (0, "memory", "checking", "Scanning memory modules\u2026"),
        (170, "memory", "offline", "Not attached \u00b7 preview"),
        (260, "history", "checking", "Looking for conversation history\u2026"),
        (430, "history", "offline", "Nothing to restore \u00b7 preview"),
        (520, "personality", "checking", "Loading personality modules\u2026"),
        (690, "personality", "offline", "Built-in defaults \u00b7 preview"),
        (820, None, "", ""),
    )

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._boot_started = False
        self._profile = _clean_profile(_PREVIEW_PROFILE)

    def is_connected(self) -> bool:
        return False

    def get_profile(self) -> dict[str, Any]:
        return copy.deepcopy(self._profile)

    def get_providers(self) -> list[dict[str, Any]]:
        return [copy.deepcopy(item) for item in _PREVIEW_PROVIDERS]

    def save_profile(self, profile: dict[str, Any]) -> None:
        self._profile = _clean_profile(profile)
        self.profileChanged.emit(self.get_profile())
        self.profileSaved.emit(
            False,
            "Preview mode \u00b7 setup kept for this session only; no backend persisted it.",
        )

    def start_boot(self) -> None:
        if self._boot_started:
            return
        self._boot_started = True
        self.bootStarted.emit()
        labels = {key: label for key, label, _detail in STANDARD_BOOT_STEPS}
        for delay, key, state, detail in self._PREVIEW_BOOT_SCRIPT:
            if key is None:
                QTimer.singleShot(delay, self._finish_preview_boot)
                continue
            label = labels[key]
            QTimer.singleShot(
                delay,
                lambda k=key, l=label, s=state, d=detail: self.bootStep.emit(k, l, s, d),
            )

    def _finish_preview_boot(self) -> None:
        summary = "Preview mode \u00b7 backend not connected"
        self.statusChanged.emit(summary)
        self.bootFinished.emit(False, summary)

    def test_provider(self, provider_id: str, config: dict[str, Any]) -> None:
        def _reply() -> None:
            self.providerTestFinished.emit(
                provider_id,
                False,
                "Preview mode \u00b7 no backend attached to test this connection.",
            )

        QTimer.singleShot(260, _reply)

    def submit_message(self, text: str) -> bool:
        self.messageReceived.emit(text)
        return False

    def submit_quick_action(self, key: str) -> None:
        return None

    def shutdown(self) -> None:
        return None
