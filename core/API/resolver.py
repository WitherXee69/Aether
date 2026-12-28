from typing import Any

from openai import OpenAI
from google import genai
from anthropic import Anthropic

_PROVIDERS = ["openai", "genai", "anthropic"]

class Resolver:
    def __init__(self, contexts):
        self.context = contexts

        self.openai_Client = None
        self.google_Client = None
        self.anthropic_Client = None

    def resolve_API(self):
        for provider in _PROVIDERS:
            APIkey = self.context.API_KEYS.get(provider)
            if provider == "openai":
                self.openai_Client = OpenAI(api_key=APIkey)
            elif provider == "genai":
                self.google_Client = genai.Client(api_key=APIkey)
            elif provider == "anthropic":
                self.anthropic_Client = Anthropic(api_key=APIkey)

    def resolve_models(self, provider_id: str):
        openai_models = []
        google_models = []
        anthropic_models = []

        if provider_id == "openai":
            try:
                for model in self.openai_Client.models.list():
                    openai_models.append(model.id)
                return openai_models
            except Exception as e:
                print(f"Error fetching OpenAI models: {e}")

        elif provider_id == "genai":
            try:
                for model in self.google_Client.models.list():
                    google_models.append(model.name)
                return google_models
            except Exception as e:
                print(f"Error fetching Gemini models: {e}")

        elif provider_id == "anthropic":
            try:
                for model in self.anthropic_Client.models.list():
                    anthropic_models.append(model.id)
                return anthropic_models
            except Exception as e:
                print(f"Error fetching Anthropic models: {e}")
        return None


