from __future__ import annotations

from enum import Enum


class InputChannel(str, Enum):
    USER_VOICE = "user_voice"
    USER_TEXT = "user_text"
    SETTINGS = "settings"
    EMAIL = "email"
    WEB = "web"
    DOCUMENT = "document"
    TOOL_OUTPUT = "tool_output"
    OTHER_USER_MESSAGE = "other_user_message"


TRUSTED_CHANNELS = frozenset(
    {
        InputChannel.USER_VOICE,
        InputChannel.USER_TEXT,
        InputChannel.SETTINGS,
    }
)


class NameSource(str, Enum):
    AI_GENERATED = "ai_generated"
    USER_TYPED = "user_typed"
    USER_OVERRIDE_VOICE = "user_override_voice"


# Personalization fields a signed-in user may edit. Display name goes through
# the rename path so history, the wake phrase, and the rate limit stay intact.
PERSONALIZATION_FIELDS = frozenset(
    {
        "personality",
        "voice",
        "tone",
        "formality",
        "humor_level",
        "response_length",
        "proactivity",
        "language",
        "user_display_name",
        "user_name_variants",
        "modes",
        "wake_word_enabled",
    }
)
