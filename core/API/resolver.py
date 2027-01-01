from typing import Any
import litellm
from pathlib import Path
import tomllib

from core.notifier import notifier

_LITELLM_PROVIDERS = {
    "openai": "openai",
    "genai": "gemini",
    "anthropic": "anthropic",
}
_PROVIDER_ALIASES = {
    "google": "genai",
    "gemini": "genai",
}
_PROVIDER_LABELS = {
    "openai": "OpenAI",
    "genai": "Gemini",
    "anthropic": "Anthropic",
}


class Resolver:
    def __init__(self, contexts):
        self.context = contexts
        self.providers: dict[str, dict[str, Any]] = {}

        with open(Path("config/ProviderConfig.toml"), "rb") as f:
            provider_data = tomllib.load(f)
        self._PROVIDERS = provider_data.get("providers", {})

    @staticmethod
    def _provider_baseURL(provider_id):
        with open(Path("config/ProviderConfig.toml"), "rb") as f:
            provider_data = tomllib.load(f)
        raw = provider_data.get("providers", {})
        for current_id, config in raw.items():
            if current_id == provider_id:
                return config.get("base_url")
        return None

    def resolve_API_runtime(self):
        for provider in self._PROVIDERS:
            APIkey = self.context.API_KEYS.get(provider)
            baseURL = self._provider_baseURL(provider)
            # datasheet = self.context.Providers_Datasheet.get(provider, {})
            self.providers[provider] = {
                "api_key": APIkey,
                "api_base": baseURL,
            }

    def _provider_config(self, provider_id: str) -> dict[str, Any]:
        pending_keys = getattr(self.context, "PENDING_API_KEYS", None) or {}
        pending_urls = getattr(self.context, "PENDING_BASE_URLS", None) or {}
        keys = getattr(self.context, "API_KEYS", None)
        if provider_id in pending_keys:
            api_key = pending_keys.get(provider_id)
        elif keys is not None:
            api_key = keys.get(provider_id)
        else:
            api_key = self.providers.get(provider_id, {}).get("api_key")

        api_base = pending_urls.get(provider_id)
        if api_base is None:
            api_base = self._provider_baseURL(provider_id)
        if api_base is None:
            api_base = self.providers.get(provider_id, {}).get("api_base")
        return {"api_key": api_key, "api_base": api_base}

    def _fetch_models(self, provider_id: str) -> list[str]:
        config = self._provider_config(provider_id)
        APIkey = config.get("api_key")
        if not APIkey:
            raise ValueError("no API key configured")

        litellm_provider = _LITELLM_PROVIDERS[provider_id]
        models = litellm.get_valid_models(
            check_provider_endpoint=True,
            custom_llm_provider=litellm_provider,
            api_key=APIkey,
            api_base=config.get("api_base"),
        )
        if not models:
            raise ValueError("provider returned no models")

        prefix = f"{litellm_provider}/"
        return [
            model[len(prefix):] if model.startswith(prefix) else model
            for model in models
        ]

    def resolve_models(self, provider_id: str):
        provider_id = _PROVIDER_ALIASES.get(provider_id, provider_id)
        if provider_id not in self._PROVIDERS:
            return None

        label = _PROVIDER_LABELS[provider_id]
        try:
            return self._fetch_models(provider_id)
        except Exception as e:
            notifier.error(f"Error fetching {label} models: {e}")
            return None

    def test_provider(self, provider_id: str) -> tuple[bool, str]:
        provider_id = _PROVIDER_ALIASES.get(provider_id, provider_id)
        if provider_id not in self._PROVIDERS:
            return False, f"Provider '{provider_id}' is not supported by the resolver."

        label = _PROVIDER_LABELS[provider_id]
        try:
            models = self._fetch_models(provider_id)
        except Exception as e:
            return False, f"{label} API check failed: {e}"
        return True, f"{label} API OK \u00b7 {len(models)} models available."
