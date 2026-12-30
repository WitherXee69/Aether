from typing import Any


class Context:
    def __init__(self):
        # Populated by the credential manager at runtime; left empty here.
        # sk
        # -proj-
        # YlQsfF1dh1wu8fuiLIxGsa3bx486s-
        # HKj63EFGmj-nZaOPO4Vx02MNB0_ktVNPq8PfJcsji_pBT3BlbkFJpazt_hlbOZu-JzSJRuasg4GcYlLx6AnwE64DmgGbGyW-EBEXUe8LQuWMuZ3GgMB6LcQdu43T8A
        self.API_KEYS: dict[str, Any] = {
            "openai": "",
            "anthropic": "sk-ant-test-1234567890abcdef",
            "genai": "sk-gen-test-1234567890abcdef"
        }

        self.Providers_Datasheet = {
            "openai":{
                "base_url": "https://api.openai.com/v1"
            },
            "anthropic":{
                "base_url": "https://api.anthropic.com/v1"
            },
            "genai":{
                "base_url": "https://generativelanguage.googleapis.com"
            }
        }

        # Runtime draft values for keys being tested before they become active.
        self.PENDING_API_KEYS: dict[str, str] = {}
        self.PENDING_BASE_URLS: dict[str, str] = {}
        # Confirmed runtime keys waiting to be written to keyring.
        self.UNSAVED_PROVIDERS: set[str] = set()
