from __future__ import annotations

import copy
import tomllib
from typing import Any

from core.notifier import notifier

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

_PROVIDER_ALIASES: dict[str, str] = {
    "google": "genai",
    "gemini": "genai",
}


def _provider_id(provider: str) -> str:
    provider_id = str(provider or "").strip().lower()
    return _PROVIDER_ALIASES.get(provider_id, provider_id)


class Engine:
    _PREVIEW_BOOT_SCRIPT: tuple[tuple[int, str | None, str, str], ...] = (
        (0, "memory", "checking", "Scanning memory modules\u2026"),
        (170, "memory", "offline", "Not attached \u00b7 preview"),
        (260, "history", "checking", "Looking for conversation history\u2026"),
        (430, "history", "offline", "Nothing to restore \u00b7 preview"),
        (520, "personality", "checking", "Loading personality modules\u2026"),
        (690, "personality", "offline", "Built-in defaults \u00b7 preview"),
        (820, None, "", ""),
    )

    def __init__(self, resolver: Any | None = None, context: Any | None = None) -> None:
        self.resolver = resolver
        self.context = context if context is not None else getattr(resolver, "context", None)
        self._boot_started = False
        self._profile = _clean_profile(_PREVIEW_PROFILE)

    @staticmethod
    def is_connected() -> bool:
        return False

    def get_profile(self) -> dict[str, Any]:
        return copy.deepcopy(self._profile)

    @staticmethod
    def get_providers() -> list[dict[str, Any]]:
        with open("config/ProviderConfig.toml", "rb") as f:
            providers_data = tomllib.load(f)
        raw = providers_data.get("providers", {})
        if isinstance(raw, dict):
            items = list(raw.values())
        elif isinstance(raw, (list, tuple)):
            items = list(raw)
        else:
            items = []
        return [copy.deepcopy(item) for item in items if isinstance(item, dict)]

    def save_profile(self, profile: dict[str, Any]) -> tuple[bool, str]:
        self._profile = _clean_profile(profile)
        self.flush_credentials()
        return (
            False,
            "Preview mode \u00b7 setup kept for this session only; no backend persisted it.",
        )

    def start_boot(self) -> dict[str, Any]:
        if self._boot_started:
            return {
                "started": False,
                "steps": [],
                "ok": False,
                "summary": "Boot already started",
                "finish_delay_ms": 0,
            }
        self._boot_started = True
        labels = {key: label for key, label, _detail in STANDARD_BOOT_STEPS}
        steps: list[dict[str, Any]] = []
        finish_delay = 0
        for delay, key, state, detail in self._PREVIEW_BOOT_SCRIPT:
            if key is None:
                finish_delay = delay
                continue
            steps.append(
                {
                    "delay_ms": delay,
                    "key": key,
                    "label": labels[key],
                    "state": state,
                    "detail": detail,
                }
            )
        return {
            "started": True,
            "steps": steps,
            "ok": False,
            "summary": "Preview mode \u00b7 backend not connected",
            "finish_delay_ms": finish_delay,
        }

    def _stage_provider(self, provider_id: str, config: dict[str, Any] | None) -> None:
        ctx = self.context
        if ctx is None:
            return
        payload = config if isinstance(config, dict) else {}
        api_key = str(payload.get("api_key") or "").strip()
        base_url = str(payload.get("base_url") or "").strip()
        pending_keys = getattr(ctx, "PENDING_API_KEYS", None)
        if not isinstance(pending_keys, dict):
            pending_keys = ctx.PENDING_API_KEYS = {}
        pending_urls = getattr(ctx, "PENDING_BASE_URLS", None)
        if not isinstance(pending_urls, dict):
            pending_urls = ctx.PENDING_BASE_URLS = {}
        if api_key:
            pending_keys[provider_id] = api_key
        else:
            pending_keys.pop(provider_id, None)
        if base_url:
            pending_urls[provider_id] = base_url
        else:
            pending_urls.pop(provider_id, None)

    def _clear_pending_provider(self, provider_id: str) -> None:
        ctx = self.context
        if ctx is None:
            return
        for attr in ("PENDING_API_KEYS", "PENDING_BASE_URLS"):
            pending = getattr(ctx, attr, None)
            if isinstance(pending, dict):
                pending.pop(provider_id, None)

    def test_provider(self, provider_id: str, config: dict[str, Any]) -> tuple[bool, str]:
        pid = _provider_id(provider_id)
        ctx = self.context
        if ctx is None or self.resolver is None or not hasattr(self.resolver, "test_provider"):
            return (
                False,
                "Preview mode \u00b7 no backend attached to test this connection.",
            )

        self._stage_provider(pid, config)
        try:
            ok, message = self.resolver.test_provider(pid)
        except Exception as exc:  # noqa: BLE001
            ok, message = False, f"API check failed: {exc}"

        if ok:
            payload = config if isinstance(config, dict) else {}
            api_key = str(payload.get("api_key") or "").strip()
            base_url = str(payload.get("base_url") or "").strip()
            if api_key:
                ctx.API_KEYS[pid] = api_key
            if base_url:
                ctx.Providers_Datasheet.setdefault(pid, {})["base_url"] = base_url
            dirty = getattr(ctx, "UNSAVED_PROVIDERS", None)
            if not isinstance(dirty, set):
                dirty = ctx.UNSAVED_PROVIDERS = set()
            dirty.add(pid)
            refresh = getattr(self.resolver, "resolve_API", None)
            if callable(refresh):
                try:
                    refresh()
                except Exception:  # noqa: BLE001
                    pass
        self._clear_pending_provider(pid)
        return bool(ok), str(message)

    def get_models(self, provider_id: str) -> list[str]:
        if self.resolver is None:
            return None
        return self.resolver.resolve_models(provider_id)

    def flush_credentials(self) -> None:
        ctx = self.context
        if ctx is None:
            return
        dirty = getattr(ctx, "UNSAVED_PROVIDERS", None)
        if not isinstance(dirty, set) or not dirty:
            return
        try:
            from core.security.credential_manager.credential_manager import CredentialManager
            manager = CredentialManager(ctx)
        except Exception as exc:  # noqa: BLE001
            notifier.error(f"Could not prepare credential storage: {exc}")
            return
        for pid in list(dirty):
            api_key = str((getattr(ctx, "API_KEYS", {}) or {}).get(pid) or "").strip()
            if not api_key:
                dirty.discard(pid)
                continue
            try:
                manager.change_credentials(pid, api_key)
            except Exception as exc:  # noqa: BLE001
                notifier.error(f"Could not save {pid} credentials: {exc}")
                continue
            dirty.discard(pid)

    def submit_message(self, text: str) -> bool:
        print(text)
        return False

    def submit_quick_action(self, key: str) -> None:
        return None

    def shutdown(self) -> None:
        self.flush_credentials()
        return None
