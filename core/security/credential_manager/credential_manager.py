import os

import keyring
from keyring.errors import PasswordDeleteError

_PROVIDER_ALIASES = {
    "google": "genai",
    "gemini": "genai",
}
_LITELLM_ENV_KEYS = {
    "openai": "OPENAI_API_KEY",
    "genai": "GEMINI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "groq": "GROQ_API_KEY",
}


class CredentialManager:
    def __init__(self, contexts):
        self.context = contexts

    providers = ["openai", "genai", "anthropic", "groq"]

    @staticmethod
    def _provider_id(provider: str) -> str:
        provider = str(provider or "").strip().lower()
        return _PROVIDER_ALIASES.get(provider, provider)

    # Set credentials for a provider
    @staticmethod
    def set_credentials(provider: str, API: str):
        provider = CredentialManager._provider_id(provider)
        keyring.set_password("Aether", provider, API)
        env_key = _LITELLM_ENV_KEYS.get(provider)
        if env_key:
            os.environ[env_key] = API

    # Get credentials for a provider
    @staticmethod
    def get_credentials(provider: str):
        provider = CredentialManager._provider_id(provider)
        return keyring.get_password("Aether", provider)

    # Get APIs for all providers
    def get_APIs(self):
        for provider in self.providers:
            API = self.get_credentials(provider)
            if API:
                self.context.API_KEYS[provider] = API
                # os.environ[_LITELLM_ENV_KEYS[provider]] = API
            else:
                self.context.API_KEYS[provider] = ""

    # Change credentials for a provider
    def change_credentials(self, provider: str, API: str):
        provider = self._provider_id(provider)
        try:
            keyring.delete_password("Aether", provider)
        except PasswordDeleteError:
            pass
        self.set_credentials(provider, API)
