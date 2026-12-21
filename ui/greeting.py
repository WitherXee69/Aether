from __future__ import annotations

from datetime import datetime

DEFAULT_COMPANION_NAME = "Aether"
DEFAULT_USER_NAME = "Wither"
MAX_NAME_LENGTH = 22


def clean_name(value: object, fallback: str) -> str:
    text = " ".join(str(value or "").split())
    if not text:
        return fallback
    return text[:MAX_NAME_LENGTH].strip() or fallback


def names_from_profile(profile: object) -> tuple[str, str]:
    data = profile if isinstance(profile, dict) else {}
    companion = clean_name(data.get("companion_name"), DEFAULT_COMPANION_NAME)
    user = clean_name(data.get("user_name"), DEFAULT_USER_NAME)
    return companion, user


def companion_beat(companion_name: object, user_name: object, hour: int | None = None) -> str:
    hour = datetime.now().hour if hour is None else int(hour) % 24
    companion = clean_name(companion_name, DEFAULT_COMPANION_NAME)
    user = clean_name(user_name, DEFAULT_USER_NAME)
    if 5 <= hour < 12:
        return f"Good morning, {user} \u2014 {companion} is awake and ready."
    if 12 <= hour < 17:
        return f"Good afternoon, {user} \u2014 {companion} is awake and ready."
    if 17 <= hour < 22:
        return f"Good evening, {user} \u2014 {companion} is awake and ready."
    return f"Still up, {user}? {companion} is awake with you."
