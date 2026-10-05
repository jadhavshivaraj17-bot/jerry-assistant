"""Voice profile, spoken preview, and pronunciation corrections.

Speed and pitch stay near a normal voice. Tone, formality, humor, and
response length choose the wording. The preview is a sentence a person
would say, not a status code.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.config_loader import load_json
from app.domain import InputChannel
from app.errors import IdentityError
from app.models import AssistantProfile
from app.services.identity_service import IdentityService
from app.services.name_text import NameRules, derive_wake_phrase, load_name_rules, normalize_display_name
from app.services.wake_phrase import WakePhraseService

_AGAIN = {"say it again", "say that again", "again"}
_WRONG = {"that's wrong", "thats wrong", "that is wrong", "wrong", "that's not right"}


class VoiceProfileService:
    def __init__(self, identity: IdentityService, wakes: WakePhraseService | None = None) -> None:
        self.identity = identity
        self.wakes = wakes or WakePhraseService()
        self.config = load_json("config/voice.json")

    def set_voice(
        self,
        session: Session,
        *,
        user_id: str,
        actor: str,
        now,
        device_id: str | None = None,
        voice_id: str | None = None,
        speed: float | None = None,
        pitch: float | None = None,
        tone: str | None = None,
        formality: str | None = None,
        humor_level: str | None = None,
        response_length: str | None = None,
    ) -> dict:
        self.identity._require_device_owner(session, user_id, device_id)
        profile = self.identity.get_profile(session, user_id=user_id)
        voice = dict(profile.voice or {})
        if voice_id is not None:
            if voice_id not in self.config["voices"]:
                raise IdentityError("invalid_action", "Pick one of the voice labels.")
            voice["voice_id"] = voice_id
        if speed is not None:
            voice["speed"] = _bounded(speed, self.config["speed"], "Speed")
        if pitch is not None:
            voice["pitch"] = _bounded(pitch, self.config["pitch"], "Pitch")
        voice.setdefault("speed", self.config["speed"]["default"])
        voice.setdefault("pitch", self.config["pitch"]["default"])
        if tone is not None:
            _choice(tone, self.config["tones"], "tone")
            profile.tone = tone
        if formality is not None:
            _choice(formality, self.config["formality"], "formality")
            profile.formality = formality
        if humor_level is not None:
            _choice(humor_level, self.config["humor"], "humor")
            profile.humor_level = humor_level
        if response_length is not None:
            _choice(response_length, self.config["response_length"], "response length")
            profile.response_length = response_length
        profile.voice = voice
        profile.version += 1
        profile.updated_at = now
        self._audit(session, profile, actor, device_id, now, "voice_profile_changed", "voice")
        session.flush()
        return self.preview_for(profile)

    def set_wake(
        self,
        session: Session,
        *,
        user_id: str,
        actor: str,
        now,
        style: str,
        phrase: str | None = None,
        accept_risk: bool = False,
        device_id: str | None = None,
    ) -> dict:
        if style not in {"hey_name", "name_only", "custom"}:
            raise IdentityError("invalid_action", "Choose Hey Name, the name alone, or a custom phrase.")
        self.identity._require_device_owner(session, user_id, device_id)
        profile = self.identity.get_profile(session, user_id=user_id)
        if not profile.display_name:
            raise IdentityError("invalid_action", "Choose a display name before a wake phrase.")
        if style == "custom":
            raw = phrase or ""
        else:
            raw = derive_wake_phrase(profile.display_name, style)
        verdict = self.wakes.accept(raw, style=style, accept_risk=accept_risk)
        if not verdict.ok or not verdict.phrase:
            return {"status": "rejected", **verdict.as_dict(), "wake_phrase": profile.wake_phrase}
        from app.services.household_service import child_wake_message, wake_collision_message

        collision = wake_collision_message(session, user_id, verdict.phrase)
        if collision:
            return {
                "status": "rejected",
                "ok": False,
                "blocked": True,
                "message": collision,
                "wake_phrase": profile.wake_phrase,
                "phrase": verdict.phrase,
            }
        child_message = child_wake_message(session, user_id, actor)
        if child_message:
            return {
                "status": "rejected",
                "ok": False,
                "blocked": True,
                "message": child_message,
                "wake_phrase": profile.wake_phrase,
            }
        profile.wake_phrase = verdict.phrase
        profile.wake_style = style
        profile.wake_phrase_custom = style == "custom"
        profile.version += 1
        profile.updated_at = now
        self._audit(session, profile, actor, device_id, now, "wake_phrase_changed", style)
        session.flush()
        return {
            "status": "applied",
            "wake_phrase": profile.wake_phrase,
            "wake_style": profile.wake_style,
            "wake_phrase_custom": profile.wake_phrase_custom,
            "risk": verdict.risk,
            "warnings": [dict(item) for item in verdict.warnings],
            "message": verdict.message,
        }

    def preview(self, session: Session, *, user_id: str) -> dict:
        profile = self.identity.get_profile(session, user_id=user_id)
        return self.preview_for(profile)

    def pronunciation(
        self,
        session: Session,
        *,
        user_id: str,
        actor: str,
        now,
        utterance: str = "",
        pronunciation: str | None = None,
        device_id: str | None = None,
    ) -> dict:
        self.identity._require_device_owner(session, user_id, device_id)
        profile = self.identity.get_profile(session, user_id=user_id)
        if not profile.display_name:
            raise IdentityError("invalid_action", "Choose a display name before a pronunciation.")
        spoken = (utterance or "").strip()
        folded = spoken.casefold().rstrip(".")
        if pronunciation:
            saved = _normalize_pronunciation(pronunciation)
            profile.pronunciation = saved
            profile.version += 1
            profile.updated_at = now
            self._audit(session, profile, actor, device_id, now, "pronunciation_changed", "override")
            session.flush()
            preview = self.preview_for(profile)
            preview.update({"action": "updated", "changed": True, "prompt": None})
            return preview
        if folded in _AGAIN:
            preview = self.preview_for(profile)
            preview.update({"action": "replay", "changed": False, "prompt": None})
            return preview
        if folded in _WRONG:
            preview = self.preview_for(profile)
            preview.update(
                {
                    "action": "ask",
                    "changed": False,
                    "prompt": "How should I say it?",
                    "speech": None,
                }
            )
            return preview
        raise IdentityError(
            "invalid_action",
            "Say it again, tell me that's wrong, or give me the pronunciation.",
        )

    def preview_for(self, profile: AssistantProfile) -> dict:
        spoken_name = profile.pronunciation or profile.display_name or "your assistant"
        sentence = _sentence(self.config, profile, spoken_name)
        for marker in self.config["robotic_markers"]:
            if marker in sentence.casefold():
                raise IdentityError("invariant", "The preview picked a robotic line.")
        voice = dict(profile.voice or {})
        return {
            "speech": sentence,
            "display_name": profile.display_name,
            "spoken_name": spoken_name,
            "pronunciation": profile.pronunciation,
            "needs_pronunciation": _needs_pronunciation(profile.display_name, profile.pronunciation),
            "wake_phrase": profile.wake_phrase,
            "wake_style": profile.wake_style,
            "voice_id": voice.get("voice_id", "default"),
            "speed": float(voice.get("speed", 1.0)),
            "pitch": float(voice.get("pitch", 1.0)),
            "tone": profile.tone,
            "formality": profile.formality,
            "humor_level": profile.humor_level,
            "response_length": profile.response_length,
        }

    def _audit(self, session, profile, actor, device_id, now, action: str, detail: str) -> None:
        account_id, tenant_id = self.identity._owner_ids(session, profile.user_id)
        self.identity.audit.append(
            session,
            tenant_id=tenant_id,
            account_id=account_id,
            user_id=profile.user_id,
            assistant_id=profile.assistant_id,
            actor=actor,
            device_id=device_id,
            action=action,
            channel=InputChannel.SETTINGS.value,
            detail=detail,
            created_at=now,
        )


def _bounded(value: float, bounds: dict, label: str) -> float:
    number = float(value)
    if not (float(bounds["min"]) <= number <= float(bounds["max"])):
        raise IdentityError(
            "invalid_action",
            f"{label} needs to stay between {bounds['min']} and {bounds['max']} so it still sounds like a person.",
        )
    return number


def _choice(value: str, allowed: list[str], label: str) -> None:
    if value not in allowed:
        raise IdentityError("invalid_action", f"That {label} isn't one I use.")


def _sentence(config: dict, profile: AssistantProfile, spoken_name: str) -> str:
    user = profile.user_display_name
    length = profile.response_length if profile.response_length in {"short", "medium", "long"} else "medium"
    key = f"{length}_user" if user else length
    text = config["samples"][key].format(user=user or "", name=spoken_name)
    if profile.formality == "high":
        text = text.replace("Hi ", "Hello ")
    if profile.humor_level == "high" and length != "short":
        text = text.rstrip(".") + "." + config["humor_suffix"]
    if profile.tone == "direct" and text.startswith("Hi "):
        text = "Hey " + text[3:]
    return text


def _normalize_pronunciation(raw: str) -> str:
    rules = load_name_rules()
    data = load_json("config/voice.json")
    limit = int(data.get("pronunciation_max_length") or 40)
    return normalize_display_name(
        raw,
        NameRules(
            min_length=rules.min_length,
            max_length=limit,
            reject_urls=rules.reject_urls,
            extra_chars=rules.extra_chars,
        ),
    )


def _needs_pronunciation(name: str | None, pronunciation: str | None) -> bool:
    if pronunciation or not name:
        return False
    return not any("a" <= ch.lower() <= "z" for ch in name)
