from typing import Any
import litellm

from core.notifier import notifier

_PROVIDERS = ["openai", "genai", "anthropic"]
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

    def resolve_API(self):
        for provider in _PROVIDERS:
            APIkey = self.context.API_KEYS.get(provider)
            datasheet = self.context.Providers_Datasheet.get(provider, {})
            self.providers[provider] = {
                "api_key": APIkey,
                "api_base": datasheet.get("base_url"),
            }

    def resolve_models(self, provider_id: str):
        provider_id = _PROVIDER_ALIASES.get(provider_id, provider_id)
        if provider_id not in _PROVIDERS:
            return None

        config = self.providers.get(provider_id)
        if config is None:
            config = {
                "api_key": self.context.API_KEYS.get(provider_id),
                "api_base": self.context.Providers_Datasheet.get(provider_id, {}).get("base_url"),
            }

        label = _PROVIDER_LABELS[provider_id]
        APIkey = config.get("api_key")
        if not APIkey:
            notifier.error(f"Error fetching {label} models: no API key configured")
            return None

        try:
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
        except Exception as e:
            notifier.error(f"Error fetching {label} models: {e}")
            return None
