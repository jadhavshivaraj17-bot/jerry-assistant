"""Onboarding state machine. Each step is saved. A later visit resumes there.

The voice step stores the voice profile, wake phrase, and pronunciation.
Playback itself runs in the client.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.config_loader import load_json
from app.domain import InputChannel, NameSource
from app.errors import IdentityError
from app.models import AssistantProfile, Device, OnboardingSession
from app.services.identity_service import IdentityService
from app.services.name_text import normalize_person_name

_ANOTHER = re.compile(
    r"^(choose another|another name|another|try again|something else)\.?$",
    re.IGNORECASE,
)
_YES = re.compile(r"^(yes|yeah|yep|sure|ok|okay|that works|sounds good)\.?$", re.IGNORECASE)
_IT_IS = re.compile(r"^(.+?)\s+it is\.?$", re.IGNORECASE)


@dataclass
class OnboardingView:
    status: str
    step: str
    variant: str
    prompt: str
    reply: str | None
    proposal: str | None
    reason: str | None
    message: str | None
    alternatives: list[str]
    category: str | None
    assistant_id: str | None
    steps: list[str]
    step_index: int
    step_count: int
    rejected_names: list[str]
    previous_name: str | None
    collected: dict
    summary: dict | None

    def as_dict(self) -> dict:
        return {
            "status": self.status,
            "step": self.step,
            "variant": self.variant,
            "prompt": self.prompt,
            "reply": self.reply,
            "proposal": self.proposal,
            "reason": self.reason,
            "message": self.message,
            "alternatives": list(self.alternatives),
            "category": self.category,
            "assistant_id": self.assistant_id,
            "steps": list(self.steps),
            "step_index": self.step_index,
            "step_count": self.step_count,
            "rejected_names": list(self.rejected_names),
            "previous_name": self.previous_name,
            "collected": self.collected,
            "summary": self.summary,
        }


class OnboardingService:
    def __init__(self, identity: IdentityService) -> None:
        self.identity = identity
        self.namer = identity.namer
        self.config = load_json("config/onboarding.json")
        self.prompts = self.config["prompts"]
        self.voices = {item["id"]: item["label"] for item in self.config["voices"]}
        self.permission_keys = tuple(self.config["permission_keys"])
        self.permission_levels = set(self.config["permission_levels"])
        self.defaults = self.config["quick_defaults"]

    def start(
        self,
        session: Session,
        *,
        user_id: str,
        actor: str,
        now: datetime,
        variant: str = "full",
        locale: str = "en",
        device_id: str | None = None,
        restart: bool = False,
    ) -> OnboardingView:
        if variant not in self.config["variants"]:
            raise IdentityError("invalid_action", "Choose full setup or the shorter setup.")
        self.identity._require_device_owner(session, user_id, device_id)
        self._ensure_profile(session, user_id=user_id, actor=actor, now=now, device_id=device_id, locale=locale)
        row = self._find(session, user_id)
        if row is None:
            row = OnboardingSession(
                id=str(uuid.uuid4()),
                user_id=user_id,
                variant=variant,
                step="welcome",
                status="in_progress",
                locale=locale or "en",
                personality=[],
                proposed_name=None,
                rejected_names=[],
                previous_name=None,
                assistant_name=None,
                name_source=None,
                user_display_name=None,
                voice_id=None,
                device_ids=[],
                permissions={},
                created_at=now,
                updated_at=now,
            )
            session.add(row)
            self._audit(session, row, actor, device_id, now, "onboarding_started", "welcome")
        elif restart and row.status != "ready":
            row.variant = variant
            row.step = "welcome"
            row.locale = locale or row.locale
            row.personality = []
            row.proposed_name = None
            row.rejected_names = []
            row.previous_name = None
            row.voice_id = None
            row.device_ids = []
            row.permissions = {}
            row.updated_at = now
        session.flush()
        return self._view(session, row)

    def current(self, session: Session, *, user_id: str) -> OnboardingView:
        return self._view(session, self._require(session, user_id))

    def quick(
        self,
        session: Session,
        *,
        user_id: str,
        actor: str,
        now: datetime,
        locale: str = "en",
        device_id: str | None = None,
    ) -> OnboardingView:
        self.identity._require_device_owner(session, user_id, device_id)
        profile = self._ensure_profile(
            session, user_id=user_id, actor=actor, now=now, device_id=device_id, locale=locale
        )
        row = self._find(session, user_id)
        if row is None:
            row = OnboardingSession(
                id=str(uuid.uuid4()),
                user_id=user_id,
                variant="quick",
                step="summary",
                status="in_progress",
                locale=locale or "en",
                personality=[],
                proposed_name=None,
                rejected_names=[],
                previous_name=None,
                assistant_name=None,
                name_source=None,
                user_display_name=None,
                voice_id=None,
                device_ids=[],
                permissions={},
                created_at=now,
                updated_at=now,
            )
            session.add(row)
            session.flush()
        elif row.status == "ready":
            return self._view(session, row)

        defaults = self.defaults
        if not row.personality:
            row.personality = list(defaults["personality"])
        if not row.voice_id:
            row.voice_id = defaults["voice_id"]
        if not row.permissions:
            row.permissions = dict(defaults["permissions"])
        if device_id and device_id not in (row.device_ids or []):
            row.device_ids = [*(row.device_ids or []), device_id]
        row.variant = "quick"
        row.locale = locale or row.locale
        row.updated_at = now
        self._write_setup_fields(session, profile, row, actor, device_id, now)
        if not profile.display_name:
            suggested = self.namer.suggest(
                personalities=list(row.personality),
                locale=row.locale,
                rejected=list(row.rejected_names or []),
            )
            if not suggested:
                raise IdentityError("no_name_available", "I don't have a name to start with.")
            result = self._assign(
                session,
                row,
                suggested,
                source=NameSource.AI_GENERATED.value,
                channel=InputChannel.SETTINGS,
                actor=actor,
                device_id=device_id,
                now=now,
            )
            if result.status == "rejected":
                row.step = "ai_name_proposal"
                row.proposed_name = suggested
                session.flush()
                return self._view(
                    session,
                    row,
                    reason=result.reason,
                    message=result.message,
                    alternatives=list(result.alternatives or []),
                    category=result.category,
                )
        row.assistant_name = profile.display_name
        row.status = "in_progress"
        if profile.user_display_name:
            row.user_display_name = profile.user_display_name
            row.step = "summary"
            reply = self.prompts["summary"]
        else:
            row.step = "user_name"
            reply = self.prompts["user_name"]
        self._audit(session, row, actor, device_id, now, "onboarding_step", "quick_setup")
        session.flush()
        return self._view(session, row, reply=reply)

    def submit(
        self,
        session: Session,
        *,
        user_id: str,
        actor: str,
        now: datetime,
        action: str,
        value=None,
        device_id: str | None = None,
        channel: InputChannel = InputChannel.SETTINGS,
    ) -> OnboardingView:
        row = self._require(session, user_id)
        if row.status == "ready":
            raise IdentityError("onboarding_complete", "Setup is already finished.")
        self.identity._require_device_owner(session, user_id, device_id)
        if action == "set_relay":
            return self._set_relay(session, row, value, actor, device_id, now)
        if action == "back":
            return self._back(session, row, actor, device_id, now)
        if action == "continue" and row.step == "welcome":
            return self._move(session, row, "personality", actor, device_id, now)
        if action == "set_personality":
            return self._set_personality(session, row, value, actor, device_id, now)
        if action == "another":
            return self._another(session, row, actor, device_id, now)
        if action == "accept":
            return self._accept_proposal(session, row, actor, device_id, now)
        if action == "type_name":
            return self._type_name(session, row, str(value or ""), actor, device_id, now)
        if action == "confirm":
            return self._confirm(session, row, actor, device_id, now, channel)
        if action == "set_user_name":
            return self._set_user_name(session, row, str(value or ""), actor, device_id, now)
        if action == "skip_user_name":
            self._expect(row, "user_name")
            return self._move(session, row, self._next(row, "user_name"), actor, device_id, now)
        if action == "set_voice":
            return self._set_voice(session, row, value, actor, device_id, now)
        if action == "set_devices":
            return self._set_devices(session, row, value, actor, device_id, now)
        if action == "set_permissions":
            return self._set_permissions(session, row, value, actor, device_id, now)
        if action == "finish":
            return self._finish(session, row, actor, device_id, now)
        raise IdentityError("invalid_action", "That action does not belong to this step.")

    def utter(
        self,
        session: Session,
        *,
        user_id: str,
        actor: str,
        now: datetime,
        text: str,
        device_id: str | None = None,
    ) -> OnboardingView:
        row = self._require(session, user_id)
        if row.status == "ready":
            raise IdentityError("onboarding_complete", "Setup is already finished.")
        spoken = (text or "").strip()
        if not spoken:
            raise IdentityError("invalid_action", "Say a name, or ask for another.")
        if row.step in {"ai_name_proposal", "name_confirm"}:
            if _ANOTHER.match(spoken):
                return self._another(session, row, actor, device_id, now)
            if _YES.match(spoken):
                if row.step == "ai_name_proposal":
                    return self._accept_proposal(session, row, actor, device_id, now)
                return self._confirm(session, row, actor, device_id, now, InputChannel.USER_TEXT)
            match = _IT_IS.match(spoken)
            if match:
                return self._confirm_named(
                    session,
                    row,
                    match.group(1),
                    actor,
                    device_id,
                    now,
                    InputChannel.USER_TEXT,
                    typed=False,
                )
            return self._type_name(session, row, spoken, actor, device_id, now)
        if row.step == "user_name":
            return self._set_user_name(session, row, spoken, actor, device_id, now)
        if row.step == "personality":
            return self._set_personality(session, row, spoken, actor, device_id, now)
        raise IdentityError(
            "invalid_action",
            "This step needs a button. Voice answers for every step arrive later.",
        )

    def _set_personality(self, session, row, value, actor, device_id, now) -> OnboardingView:
        self._expect(row, "personality")
        parsed = self.namer.parse_personalities(value if isinstance(value, list) else str(value or ""))
        if not parsed:
            raise IdentityError("invalid_personality", "Pick a style from the list.")
        profile = self.identity.get_profile(session, user_id=row.user_id)
        row.personality = parsed
        row.rejected_names = []
        row.previous_name = None
        self._write_setup_fields(session, profile, row, actor, device_id, now)
        proposal = self._offer(row, profile)
        if proposal is None:
            raise IdentityError("no_name_available", "I don't have a name to offer for that style.")
        row.proposed_name = proposal
        row.name_source = NameSource.AI_GENERATED.value
        return self._move(session, row, "ai_name_proposal", actor, device_id, now)

    def _another(self, session, row, actor, device_id, now) -> OnboardingView:
        self._expect(row, "ai_name_proposal", "name_confirm")
        profile = self.identity.get_profile(session, user_id=row.user_id)
        current = row.proposed_name
        rejected = [*(row.rejected_names or [])]
        if current and current not in rejected:
            rejected.append(current)
        row.rejected_names = rejected
        row.previous_name = current
        proposal = self.namer.suggest(
            personalities=list(row.personality or []),
            locale=row.locale,
            rejected=rejected,
            previous=current,
            current=profile.display_name,
        )
        if not proposal:
            raise IdentityError("no_name_available", "I don't have another name to offer from this pool.")
        row.proposed_name = proposal
        row.name_source = NameSource.AI_GENERATED.value
        row.step = "ai_name_proposal"
        row.updated_at = now
        self._audit(session, row, actor, device_id, now, "onboarding_step", "another")
        session.flush()
        return self._view(session, row, reply=self._line("proposal", name=proposal))

    def _accept_proposal(self, session, row, actor, device_id, now) -> OnboardingView:
        self._expect(row, "ai_name_proposal")
        if not row.proposed_name:
            raise IdentityError("invalid_action", "I need a name to confirm.")
        row.name_source = row.name_source or NameSource.AI_GENERATED.value
        return self._move(session, row, "name_confirm", actor, device_id, now)

    def _type_name(self, session, row, raw, actor, device_id, now) -> OnboardingView:
        self._expect(row, "ai_name_proposal", "name_confirm")
        profile = self.identity.get_profile(session, user_id=row.user_id)
        verdict = self.namer.evaluate(
            raw,
            personalities=list(row.personality or []),
            locale=row.locale,
            rejected=list(row.rejected_names or []),
            current=profile.display_name,
        )
        if not verdict.ok or not verdict.name:
            return self._reject_view(session, row, verdict)
        row.proposed_name = verdict.name
        row.name_source = NameSource.USER_TYPED.value
        return self._move(session, row, "name_confirm", actor, device_id, now)

    def _confirm(self, session, row, actor, device_id, now, channel: InputChannel) -> OnboardingView:
        self._expect(row, "name_confirm")
        if not row.proposed_name:
            raise IdentityError("invalid_action", "I need a name to confirm.")
        return self._confirm_named(
            session,
            row,
            row.proposed_name,
            actor,
            device_id,
            now,
            channel,
            typed=row.name_source == NameSource.USER_TYPED.value,
        )

    def _confirm_named(
        self,
        session,
        row,
        raw: str,
        actor,
        device_id,
        now,
        channel: InputChannel,
        *,
        typed: bool,
    ) -> OnboardingView:
        self._expect(row, "ai_name_proposal", "name_confirm")
        profile = self.identity.get_profile(session, user_id=row.user_id)
        verdict = self.namer.evaluate(
            raw,
            personalities=list(profile.personality or row.personality or []),
            locale=row.locale,
            current=profile.display_name,
        )
        if not verdict.ok or not verdict.name:
            return self._reject_view(session, row, verdict)
        chosen = verdict.name
        matches_proposal = bool(row.proposed_name) and row.proposed_name.casefold() == chosen.casefold()
        source = NameSource.USER_TYPED.value
        if matches_proposal and not typed:
            source = NameSource.AI_GENERATED.value
        elif matches_proposal and row.name_source == NameSource.AI_GENERATED.value and not typed:
            source = NameSource.AI_GENERATED.value
        held = row.proposed_name
        result = self._assign(
            session,
            row,
            chosen,
            source=source,
            channel=channel,
            actor=actor,
            device_id=device_id,
            now=now,
        )
        if result.status == "rejected":
            row.proposed_name = held
            session.flush()
            return self._view(
                session,
                row,
                reason=result.reason,
                message=result.message,
                alternatives=list(result.alternatives or []),
                category=result.category,
            )
        row.proposed_name = result.display_name
        row.assistant_name = result.display_name
        row.name_source = result.name_source
        reply = self._line("name_accepted", name=result.display_name)
        return self._move(session, row, "user_name", actor, device_id, now, reply=reply)

    def _set_user_name(self, session, row, raw, actor, device_id, now) -> OnboardingView:
        self._expect(row, "user_name")
        try:
            name = normalize_person_name(raw, self.namer.rules)
        except IdentityError as exc:
            return self._view(
                session,
                row,
                reason=exc.code,
                message=_person_message(exc),
                category=exc.detail,
            )
        profile = self.identity.get_profile(session, user_id=row.user_id)
        row.user_display_name = name
        variants = dict(profile.user_name_variants or {})
        variants.update({"full": name, "first": name})
        profile.user_name_variants = variants
        profile.user_display_name = name
        profile.version += 1
        profile.updated_at = now
        assistant = row.assistant_name or profile.display_name
        reply = self._line("introduced", user=name, name=assistant)
        return self._move(session, row, self._next(row, "user_name"), actor, device_id, now, reply=reply)

    def _set_voice(self, session, row, value, actor, device_id, now) -> OnboardingView:
        self._expect(row, "voice")
        payload = value if isinstance(value, dict) else {"voice_id": value}
        voice_id = str(payload.get("voice_id") or row.voice_id or "default")
        if voice_id not in self.voices:
            raise IdentityError("invalid_action", "Pick one of the voice labels.")
        row.voice_id = voice_id
        profile = self.identity.get_profile(session, user_id=row.user_id)
        from app.services.voice_profile import VoiceProfileService

        voices = VoiceProfileService(self.identity)
        voices.set_voice(
            session,
            user_id=row.user_id,
            actor=actor,
            now=now,
            device_id=device_id,
            voice_id=voice_id,
            speed=payload.get("speed"),
            pitch=payload.get("pitch"),
            tone=payload.get("tone"),
            formality=payload.get("formality"),
            humor_level=payload.get("humor_level"),
            response_length=payload.get("response_length"),
        )
        if payload.get("wake_style"):
            wake = voices.set_wake(
                session,
                user_id=row.user_id,
                actor=actor,
                now=now,
                device_id=device_id,
                style=str(payload.get("wake_style")),
                phrase=payload.get("wake_phrase"),
                accept_risk=bool(payload.get("accept_risk")),
            )
            if wake.get("status") == "rejected":
                return self._view(
                    session,
                    row,
                    reason="invalid_name",
                    message=wake.get("message") or "That wake phrase won't work.",
                )
        if payload.get("pronunciation"):
            voices.pronunciation(
                session,
                user_id=row.user_id,
                actor=actor,
                now=now,
                device_id=device_id,
                utterance="",
                pronunciation=str(payload.get("pronunciation")),
            )
        self._write_setup_fields(session, profile, row, actor, device_id, now)
        return self._move(session, row, "devices", actor, device_id, now)

    def _set_devices(self, session, row, value, actor, device_id, now) -> OnboardingView:
        self._expect(row, "devices")
        ids = [] if value is None else list(value)
        if not isinstance(ids, list) or not all(isinstance(item, str) for item in ids):
            raise IdentityError("invalid_action", "Choose devices from your account.")
        for item in ids:
            self.identity._require_device_owner(session, row.user_id, item)
        row.device_ids = ids
        profile = self.identity.get_profile(session, user_id=row.user_id)
        self._write_setup_fields(session, profile, row, actor, device_id, now)
        return self._move(session, row, "permissions", actor, device_id, now)

    def _set_permissions(self, session, row, value, actor, device_id, now) -> OnboardingView:
        self._expect(row, "permissions")
        if not isinstance(value, dict):
            raise IdentityError("invalid_action", "Choose a level for each permission.")
        unknown = set(value) - set(self.permission_keys)
        if unknown or set(value) != set(self.permission_keys):
            raise IdentityError("invalid_action", "Choose a level for each permission.")
        if any(level not in self.permission_levels for level in value.values()):
            raise IdentityError("invalid_action", "That permission level is not one I know.")
        row.permissions = {key: value[key] for key in self.permission_keys}
        profile = self.identity.get_profile(session, user_id=row.user_id)
        self._write_setup_fields(session, profile, row, actor, device_id, now)
        return self._move(session, row, "summary", actor, device_id, now)

    def _set_relay(self, session, row, value, actor, device_id, now) -> OnboardingView:
        if not isinstance(value, dict):
            raise IdentityError("invalid_action", "Choose the JERRY cloud or a relay on your own machine.")
        mode = value.get("mode")
        if mode not in {"hosted", "self_hosted"}:
            raise IdentityError("invalid_action", "Choose the JERRY cloud or a relay on your own machine.")
        relay = load_json("config/relay.json")
        if mode == "hosted":
            url = relay["hosted_base_url"]
        else:
            url = str(value.get("url") or "").strip()
            if not (url.startswith("http://") or url.startswith("https://")):
                raise IdentityError("invalid_action", "Enter the address of the relay on your machine.")
        row.relay_mode = mode
        row.relay_url = url
        row.updated_at = now
        self._audit(session, row, actor, device_id, now, "relay_chosen", f"{mode} {url}")
        session.flush()
        return self._view(session, row)

    def _finish(self, session, row, actor, device_id, now) -> OnboardingView:
        self._expect(row, "summary")
        profile = self.identity.get_profile(session, user_id=row.user_id)
        if not row.relay_mode:
            raise IdentityError(
                "invalid_action",
                "Choose the JERRY cloud or a relay on your own machine before finishing.",
            )
        if not profile.display_name:
            raise IdentityError("invalid_action", "Choose an assistant name before finishing.")
        row.step = "ready"
        row.status = "ready"
        row.assistant_name = profile.display_name
        row.updated_at = now
        self._audit(session, row, actor, device_id, now, "onboarding_completed", "ready")
        session.flush()
        return self._view(session, row, reply=self._line("ready", name=profile.display_name))

    def _back(self, session, row, actor, device_id, now) -> OnboardingView:
        steps = self._steps(row.variant)
        index = steps.index(row.step)
        if index == 0:
            raise IdentityError("invalid_action", "This is the first step.")
        row.step = steps[index - 1]
        row.updated_at = now
        self._audit(session, row, actor, device_id, now, "onboarding_step", "back")
        session.flush()
        return self._view(session, row)

    def _move(self, session, row, step, actor, device_id, now, reply: str | None = None) -> OnboardingView:
        row.step = step
        row.updated_at = now
        self._audit(session, row, actor, device_id, now, "onboarding_step", step)
        session.flush()
        return self._view(session, row, reply=reply)

    def _offer(self, row, profile: AssistantProfile) -> str | None:
        return self.namer.suggest(
            personalities=list(row.personality or []),
            locale=row.locale,
            rejected=list(row.rejected_names or []),
            previous=row.previous_name,
            current=profile.display_name,
        )

    def _assign(self, session, row, name, *, source, channel, actor, device_id, now):
        return self.identity.apply_display_name(
            session,
            user_id=row.user_id,
            new_name=name,
            channel=channel,
            authenticated=True,
            actor=actor,
            now=now,
            device_id=device_id,
            name_source=source,
        )

    def _write_setup_fields(self, session, profile, row, actor, device_id, now) -> None:
        language = (row.locale or "en").split("-")[0][:16] or "en"
        voice_id = row.voice_id or self.defaults["voice_id"]
        existing_voice = dict(profile.voice or {})
        modes = dict(profile.modes or {})
        if row.permissions:
            modes["permissions"] = dict(row.permissions)
        changes = {
            "personality": list(row.personality or []),
            "language": language,
            "voice": {
                "voice_id": voice_id,
                "speed": existing_voice.get("speed", 1.0),
                "pitch": existing_voice.get("pitch", 1.0),
            },
            "modes": modes,
            "device_overrides": [{"device_id": item} for item in (row.device_ids or [])],
        }
        if row.variant == "quick":
            changes.update(
                {
                    "tone": self.defaults["tone"],
                    "formality": self.defaults["formality"],
                    "humor_level": self.defaults["humor_level"],
                    "response_length": self.defaults["response_length"],
                    "proactivity": self.defaults["proactivity"],
                }
            )
        for key, value in changes.items():
            setattr(profile, key, value)
        profile.version += 1
        profile.updated_at = now
        session.flush()

    def _ensure_profile(self, session, *, user_id, actor, now, device_id, locale) -> AssistantProfile:
        found = self.identity.find_profile(session, user_id=user_id)
        if found is not None:
            return found
        created = self.identity.create_profile(
            session,
            user_id=user_id,
            actor=actor,
            now=now,
            device_id=device_id,
        )
        if created.status != "created" or not created.assistant_id:
            raise IdentityError("invariant", "The assistant profile could not be created.")
        profile = self.identity.get_profile(session, user_id=user_id)
        if locale:
            profile.language = locale.split("-")[0][:16] or profile.language
        return profile

    def _reject_view(self, session, row, verdict) -> OnboardingView:
        session.flush()
        return self._view(
            session,
            row,
            reason=verdict.reason,
            message=verdict.message,
            alternatives=list(verdict.alternatives),
            category=verdict.category,
        )

    def _view(
        self,
        session: Session,
        row: OnboardingSession,
        *,
        reply: str | None = None,
        reason: str | None = None,
        message: str | None = None,
        alternatives: list[str] | None = None,
        category: str | None = None,
    ) -> OnboardingView:
        profile = self.identity.get_profile(session, user_id=row.user_id)
        steps = self._steps(row.variant)
        visible = [step for step in steps if step != "ready"]
        if row.step == "ready":
            index = len(visible)
        else:
            index = visible.index(row.step)
        name = profile.display_name or row.proposed_name
        summary = self._summary(session, row, profile) if row.step in {"summary", "ready"} else None
        return OnboardingView(
            status=row.status,
            step=row.step,
            variant=row.variant,
            prompt=self._prompt(row, name),
            reply=reply,
            proposal=row.proposed_name,
            reason=reason,
            message=message,
            alternatives=list(alternatives or []),
            category=category,
            assistant_id=profile.assistant_id,
            steps=steps,
            step_index=index,
            step_count=len(visible),
            rejected_names=list(row.rejected_names or []),
            previous_name=row.previous_name,
            collected={
                "personality": list(row.personality or []),
                "proposed_name": row.proposed_name,
                "assistant_name": profile.display_name,
                "user_display_name": row.user_display_name or profile.user_display_name,
                "voice_id": row.voice_id,
                "device_ids": list(row.device_ids or []),
                "permissions": dict(row.permissions or {}),
                "name_source": profile.name_source,
                "relay_mode": row.relay_mode,
                "relay_url": row.relay_url,
            },
            summary=summary,
        )

    def _summary(self, session, row, profile: AssistantProfile) -> dict:
        devices = []
        for device_id in row.device_ids or []:
            device = session.get(Device, device_id)
            if device is None:
                continue
            devices.append({"id": device.id, "name": device.name, "platform": device.platform})
        voice_id = (profile.voice or {}).get("voice_id") or row.voice_id
        user_name = profile.user_display_name
        greeting = None
        if user_name and profile.display_name:
            greeting = self._line("introduced", user=user_name, name=profile.display_name)
        permissions = {}
        modes = profile.modes or {}
        if isinstance(modes, dict) and isinstance(modes.get("permissions"), dict):
            permissions = dict(modes["permissions"])
        elif row.permissions:
            permissions = dict(row.permissions)
        return {
            "assistant_id": profile.assistant_id,
            "display_name": profile.display_name,
            "wake_phrase": profile.wake_phrase,
            "wake_style": profile.wake_style,
            "pronunciation": profile.pronunciation,
            "name_source": profile.name_source,
            "user_display_name": user_name,
            "personality": list(profile.personality or []),
            "voice": {
                "voice_id": voice_id,
                "label": self.voices.get(voice_id, voice_id),
                "speed": (profile.voice or {}).get("speed", 1.0),
                "pitch": (profile.voice or {}).get("pitch", 1.0),
            },
            "language": profile.language,
            "devices": devices,
            "permissions": permissions,
            "variant": row.variant,
            "greeting": greeting,
            "relay": {"mode": row.relay_mode, "url": row.relay_url},
        }

    def _prompt(self, row: OnboardingSession, name: str | None) -> str:
        step = row.step
        if step == "proposal" or step == "ai_name_proposal":
            return self._line("proposal", name=name or "a name")
        if step == "name_confirm":
            return self._line("confirm", name=name or "that")
        if step == "ready":
            return self._line("ready", name=row.assistant_name or name or "your assistant")
        if step == "user_name":
            return self.prompts["user_name"]
        return self.prompts.get(step, "")

    def _line(self, key: str, **values: str | None) -> str:
        return self.prompts[key].format(**values)

    def _steps(self, variant: str) -> list[str]:
        if variant == "quick":
            return ["user_name", "summary", "ready"]
        return list(self.config["variants"][variant])

    def _next(self, row, step: str) -> str:
        steps = self._steps(row.variant)
        return steps[steps.index(step) + 1]

    def _expect(self, row, *steps: str) -> None:
        if row.step not in steps:
            raise IdentityError("invalid_action", "That action does not belong to this step.")

    def _require(self, session, user_id: str) -> OnboardingSession:
        row = self._find(session, user_id)
        if row is None:
            raise IdentityError("onboarding_missing", "Setup has not been started.")
        return row

    def _find(self, session, user_id: str) -> OnboardingSession | None:
        return (
            session.query(OnboardingSession)
            .filter(OnboardingSession.user_id == user_id)
            .one_or_none()
        )

    def _audit(self, session, row, actor, device_id, now, action: str, detail: str) -> None:
        profile = self.identity.find_profile(session, user_id=row.user_id)
        account_id, tenant_id = self.identity._owner_ids(session, row.user_id)
        self.identity.audit.append(
            session,
            tenant_id=tenant_id,
            account_id=account_id,
            user_id=row.user_id,
            assistant_id=profile.assistant_id if profile else None,
            actor=actor,
            device_id=device_id,
            action=action,
            channel=InputChannel.SETTINGS.value,
            detail=detail,
            created_at=now,
        )


def _person_message(exc: IdentityError) -> str:
    if exc.detail == "url":
        return "Names can't be links."
    if exc.detail == "length":
        return "Names need to be 2–60 characters."
    return "Names can use letters, spaces, apostrophes, and hyphens. No emoji or symbols."
