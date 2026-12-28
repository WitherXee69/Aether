import keyring

class CredManager:
    def __init__(self, contexts):
        self.context = contexts

    providers = ["openai", "genai", "anthropic", "groq"]

    @staticmethod
    def set_credentials(provider: str, API: str):
        keyring.set_password("Aether", provider, API)

    @staticmethod
    def get_credentials(provider: str):
        API = keyring.get_password("Aether", provider)
        return API.password

    def get_APIs(self):
        for provider in self.providers:
            API = keyring.get_password("Aether", provider)
            if API.password:
                self.context.API_KEYS[provider] = API.password
            else:
                self.context.API_KEYS[provider] = "No API found"


    def change_credentials(self, provider: str, API: str):
        keyring.delete_password("Aether", provider)
        self.set_credentials(provider, API)
