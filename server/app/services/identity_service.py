from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.domain import PERSONALIZATION_FIELDS, TRUSTED_CHANNELS, InputChannel, NameSource
from app.errors import IdentityError
from app.models import Account, AssistantProfile, Device, NameHistory, User
from app.services.assistant_id import generate_assistant_id
from app.services.audit_service import AuditService
from app.services.name_text import derive_wake_phrase, text_direction
from app.services.naming_engine import NamingEngine, _english_list
from app.services.rename_commands import parse_direct_rename
from app.services.safety_filter import NameVerdict


@dataclass
class MutationResult:
    status: str
    assistant_id: str | None
    display_name: str | None
    wake_phrase: str | None
    name_source: str | None
    version: int | None
    reason: str | None = None
    message: str | None = None
    alternatives: list[str] | None = None
    category: str | None = None

    def as_dict(self) -> dict:
        return {
            "status": self.status,
            "reason": self.reason,
            "assistant_id": self.assistant_id,
            "display_name": self.display_name,
            "wake_phrase": self.wake_phrase,
            "name_source": self.name_source,
            "version": self.version,
            "message": self.message,
            "alternatives": list(self.alternatives or []),
            "category": self.category,
        }


def profile_view(profile: AssistantProfile) -> dict:
    return {
        "assistant_id": profile.assistant_id,
        "user_id": profile.user_id,
        "display_name": profile.display_name,
        "text_direction": text_direction(profile.display_name),
        "name_source": profile.name_source,
        "personality": profile.personality,
        "voice": profile.voice,
        "language": profile.language,
        "tone": profile.tone,
        "formality": profile.formality,
        "humor_level": profile.humor_level,
        "response_length": profile.response_length,
        "proactivity": profile.proactivity,
        "wake_phrase": profile.wake_phrase,
        "wake_phrase_custom": profile.wake_phrase_custom,
        "wake_style": profile.wake_style,
        "pronunciation": profile.pronunciation,
        "wake_word_enabled": profile.wake_word_enabled,
        "user_display_name": profile.user_display_name,
        "user_name_variants": profile.user_name_variants,
        "modes": profile.modes,
        "device_overrides": profile.device_overrides,
        "version": profile.version,
        "created_at": profile.created_at.isoformat(timespec="seconds"),
        "updated_at": profile.updated_at.isoformat(timespec="seconds"),
    }


class IdentityService:
    """Profile persistence, rename invariants, and the naming engine.

    Onboarding stays in Phase 3. Every name written here goes through the safety filter.
    """

    def __init__(
        self,
        *,
        rate_limit_per_day: int = 10,
        undo_window: timedelta = timedelta(minutes=10),
        audit: AuditService | None = None,
        namer: NamingEngine | None = None,
    ) -> None:
        self.rate_limit_per_day = rate_limit_per_day
        self.undo_window = undo_window
        self.audit = audit or AuditService()
        self.namer = namer or NamingEngine()
        self.rules = self.namer.rules

    def create_profile(
        self,
        session: Session,
        *,
        user_id: str,
        actor: str,
        now: datetime,
        display_name: str | None = None,
        name_source: str | None = None,
        device_id: str | None = None,
        requested_assistant_id: str | None = None,
    ) -> MutationResult:
        if requested_assistant_id is not None:
            raise IdentityError("invariant", "assistant_id is server-generated and cannot be supplied.")
        self._require_device_owner(session, user_id, device_id)
        if session.get(User, user_id) is None:
            raise IdentityError("profile_missing", "Unknown user.")
        existing = self._find_profile(session, user_id)
        if existing is not None:
            return self._result(existing, status="rejected", reason="profile_exists")

        normalized = None
        if display_name is not None:
            verdict = self.namer.evaluate(display_name, locale="en")
            if not verdict.ok:
                return self._verdict_result(verdict)
            normalized = verdict.name
            if name_source not in {item.value for item in NameSource}:
                raise IdentityError("invalid_name", "name_source is required when setting a display name.")

        profile = AssistantProfile(
            assistant_id=generate_assistant_id(session),
            user_id=user_id,
            display_name=normalized,
            name_source=name_source if normalized else None,
            personality=[],
            voice={"voice_id": "default", "speed": 1.0, "pitch": 1.0},
            language="en",
            tone="neutral",
            formality="medium",
            humor_level="medium",
            response_length="medium",
            proactivity="medium",
            wake_phrase=derive_wake_phrase(normalized) if normalized else None,
            wake_phrase_custom=False,
            wake_style="hey_name",
            pronunciation=None,
            wake_word_enabled=True,
            user_display_name=None,
            user_name_variants={"full": None, "first": None, "nickname": None, "professional": None},
            modes={"professional": {}, "personal": {}},
            device_overrides=[],
            version=1,
            created_at=now,
            updated_at=now,
        )
        session.add(profile)
        session.flush()
        if normalized is not None:
            self._append_history(
                session,
                profile=profile,
                previous_name=None,
                new_name=normalized,
                name_source=name_source,
                actor=actor,
                device_id=device_id,
                channel=InputChannel.SETTINGS.value,
                change_kind="initial",
                now=now,
            )
        account_id, tenant_id = self._owner_ids(session, user_id)
        self.audit.append(
            session,
            tenant_id=tenant_id,
            account_id=account_id,
            user_id=user_id,
            assistant_id=profile.assistant_id,
            actor=actor,
            device_id=device_id,
            action="profile_created",
            channel=InputChannel.SETTINGS.value,
            old_value=None,
            new_value=_dump(
                {
                    "assistant_id": profile.assistant_id,
                    "display_name": profile.display_name,
                    "wake_phrase": profile.wake_phrase,
                }
            ),
            detail="create",
            created_at=now,
        )
        session.flush()
        return self._result(profile, status="created")

    def handle_utterance(
        self,
        session: Session,
        *,
        user_id: str,
        text: str,
        channel: InputChannel,
        authenticated: bool,
        actor: str,
        now: datetime,
        device_id: str | None = None,
        claimed_assistant_id: str | None = None,
    ) -> MutationResult:
        parsed = parse_direct_rename(text)
        profile = self._require_profile(session, user_id)
        self._reject_claimed_id(profile, claimed_assistant_id)
        if parsed is None:
            return self._result(profile, status="ignored", reason="not_a_rename_command")
        return self.apply_display_name(
            session,
            user_id=user_id,
            new_name=parsed,
            channel=channel,
            authenticated=authenticated,
            actor=actor,
            now=now,
            device_id=device_id,
            claimed_assistant_id=claimed_assistant_id,
        )

    def apply_display_name(
        self,
        session: Session,
        *,
        user_id: str,
        new_name: str,
        channel: InputChannel,
        authenticated: bool,
        actor: str,
        now: datetime,
        device_id: str | None = None,
        claimed_assistant_id: str | None = None,
        name_source: str | None = None,
    ) -> MutationResult:
        if name_source is not None and name_source not in {item.value for item in NameSource}:
            raise IdentityError("invalid_name", "name_source is not recognized.")
        self._require_device_owner(session, user_id, device_id)
        profile = self._require_profile(session, user_id)
        self._reject_claimed_id(profile, claimed_assistant_id)
        refusal = self._refusal(session, profile, channel, authenticated, actor, device_id, now, new_name)
        if refusal is not None:
            session.flush()
            return refusal
        verdict = self.namer.evaluate(
            new_name,
            personalities=list(profile.personality or []),
            locale=profile.language,
            current=profile.display_name,
        )
        if not verdict.ok:
            self._audit_rejection(
                session,
                profile=profile,
                actor=actor,
                device_id=device_id,
                channel=channel,
                now=now,
                reason=verdict.reason or "invalid_name",
                attempted=new_name,
                detail=_verdict_detail(verdict),
            )
            session.flush()
            return self._result(
                profile,
                status="rejected",
                reason=verdict.reason,
                message=verdict.message,
                alternatives=list(verdict.alternatives),
                category=verdict.category,
            )
        normalized = verdict.name
        if profile.display_name and normalized and profile.display_name.casefold() == normalized.casefold():
            return self._result(profile, status="unchanged", reason="same_name")
        from app.services.household_service import child_rename_message
        from app.services.tenant_policy import name_policy_message

        policy_message = name_policy_message(session, user_id, normalized or "")
        if policy_message:
            self._audit_rejection(
                session,
                profile=profile,
                actor=actor,
                device_id=device_id,
                channel=channel,
                now=now,
                reason="naming_policy",
                attempted=normalized or new_name,
                detail=policy_message,
            )
            session.flush()
            return self._result(profile, status="rejected", reason="naming_policy", message=policy_message)
        child_message = child_rename_message(session, user_id, actor)
        if child_message:
            self._audit_rejection(
                session,
                profile=profile,
                actor=actor,
                device_id=device_id,
                channel=channel,
                now=now,
                reason="child_restricted",
                attempted=normalized or new_name,
                detail=child_message,
            )
            session.flush()
            return self._result(profile, status="rejected", reason="child_restricted", message=child_message)
        if self._applies_today(session, profile.assistant_id, now) >= self.rate_limit_per_day:
            self._audit_rejection(
                session,
                profile=profile,
                actor=actor,
                device_id=device_id,
                channel=channel,
                now=now,
                reason="rate_limited",
                attempted=normalized,
            )
            session.flush()
            return self._result(profile, status="rejected", reason="rate_limited")
        self._write_name(
            session,
            profile=profile,
            new_name=normalized,
            kind="apply",
            source=name_source or _source_for(channel),
            channel=channel,
            actor=actor,
            device_id=device_id,
            now=now,
        )
        session.flush()
        return self._result(profile, status="applied", message=_applied_message(profile))

    def undo_last_rename(self, session: Session, **kwargs) -> MutationResult:
        return self._restore(session, change_kind="undo", **kwargs)

    def revert_to_previous(self, session: Session, **kwargs) -> MutationResult:
        return self._restore(session, change_kind="revert", **kwargs)

    def update_personalization(
        self,
        session: Session,
        *,
        user_id: str,
        fields: dict,
        channel: InputChannel,
        authenticated: bool,
        actor: str,
        now: datetime,
        reauthenticated: bool,
        device_id: str | None = None,
        claimed_assistant_id: str | None = None,
    ) -> MutationResult:
        if not authenticated:
            raise IdentityError("not_authenticated", "Sign in is required.")
        if channel not in TRUSTED_CHANNELS:
            raise IdentityError("untrusted_channel", "This channel cannot change identity.")
        if not fields:
            raise IdentityError("invariant", "No fields to update.")
        blocked = set(fields) - PERSONALIZATION_FIELDS
        if blocked:
            raise IdentityError(
                "invariant",
                "These fields cannot be changed with a personalization update: "
                + ", ".join(sorted(blocked)),
            )
        self._require_device_owner(session, user_id, device_id)
        profile = self._require_profile(session, user_id)
        self._reject_claimed_id(profile, claimed_assistant_id)
        sensitive = True
        if device_id is not None:
            device = session.get(Device, device_id)
            sensitive = bool(device and device.sensitive)
        if len(fields) >= 2 and sensitive and not reauthenticated:
            raise IdentityError(
                "reauth_required",
                "Changing several identity fields on this device needs you to sign in again.",
            )
        from app.services.household_service import child_personality_message
        from app.services.tenant_policy import bounds_violation

        bounded = bounds_violation(session, user_id, fields)
        if bounded:
            raise IdentityError("naming_policy", bounded)
        personality_block = child_personality_message(session, user_id, fields.get("personality") if "personality" in fields else None)
        if personality_block:
            raise IdentityError("child_restricted", personality_block)
        old = {key: getattr(profile, key) for key in fields}
        for key, value in fields.items():
            setattr(profile, key, value)
        profile.version += 1
        profile.updated_at = now
        account_id, tenant_id = self._owner_ids(session, user_id)
        self.audit.append(
            session,
            tenant_id=tenant_id,
            account_id=account_id,
            user_id=user_id,
            assistant_id=profile.assistant_id,
            actor=actor,
            device_id=device_id,
            action="personalization_changed",
            channel=channel.value,
            old_value=_dump(old),
            new_value=_dump({key: getattr(profile, key) for key in fields}),
            detail="personalization",
            created_at=now,
        )
        session.flush()
        return self._result(profile, status="applied")

    def get_profile(self, session: Session, *, user_id: str) -> AssistantProfile:
        return self._require_profile(session, user_id)

    def find_profile(self, session: Session, *, user_id: str) -> AssistantProfile | None:
        return self._find_profile(session, user_id)

    def validate_name(
        self,
        raw: str,
        *,
        personalities: list[str] | None = None,
        locale: str | None = None,
        rejected: list[str] | None = None,
        current: str | None = None,
    ) -> NameVerdict:
        return self.namer.evaluate(
            raw,
            personalities=personalities,
            locale=locale,
            rejected=rejected,
            current=current,
        )

    def suggest_names(
        self,
        *,
        personalities: list[str] | None = None,
        locale: str | None = None,
        rejected: list[str] | None = None,
        previous: str | None = None,
        current: str | None = None,
        count: int = 1,
    ) -> dict:
        names = self.namer.suggest_many(
            personalities=personalities,
            locale=locale,
            rejected=rejected,
            previous=previous,
            current=current,
            count=count,
        )
        if not names:
            raise IdentityError("no_name_available", "I don't have another name to offer from this pool.")
        if len(names) == 1:
            message = f"How about {names[0]}?"
        else:
            message = f"How about {_english_list(names)}?"
        return {
            "status": "suggested",
            "names": names,
            "message": message,
            "config": self.namer.catalog.versions(),
        }

    def list_name_history(self, session: Session, *, user_id: str) -> list[NameHistory]:
        profile = self._require_profile(session, user_id)
        return (
            session.query(NameHistory)
            .filter(NameHistory.assistant_id == profile.assistant_id)
            .order_by(NameHistory.seq.asc())
            .all()
        )

    def _restore(
        self,
        session: Session,
        *,
        change_kind: str,
        user_id: str,
        channel: InputChannel,
        authenticated: bool,
        actor: str,
        now: datetime,
        device_id: str | None = None,
        claimed_assistant_id: str | None = None,
    ) -> MutationResult:
        if not authenticated:
            raise IdentityError("not_authenticated", "Undo requires an authenticated user.")
        if channel not in TRUSTED_CHANNELS:
            raise IdentityError("untrusted_channel", "Undo is only available from your own channels.")
        self._require_device_owner(session, user_id, device_id)
        profile = self._require_profile(session, user_id)
        self._reject_claimed_id(profile, claimed_assistant_id)
        last = (
            session.query(NameHistory)
            .filter(NameHistory.assistant_id == profile.assistant_id)
            .order_by(NameHistory.seq.desc())
            .first()
        )
        if last is None or last.change_kind not in {"apply", "revert"}:
            raise IdentityError("nothing_to_undo", "There is no rename to undo.")
        if now - last.changed_at > self.undo_window:
            raise IdentityError("undo_window", "The undo window has closed.")
        self._write_name(
            session,
            profile=profile,
            new_name=last.previous_name,
            kind=change_kind,
            source=_source_for(channel),
            channel=channel,
            actor=actor,
            device_id=device_id,
            now=now,
        )
        session.flush()
        return self._result(profile, status="applied", message=_applied_message(profile))

    def _write_name(
        self,
        session: Session,
        *,
        profile: AssistantProfile,
        new_name: str | None,
        kind: str,
        source: str,
        channel: InputChannel,
        actor: str,
        device_id: str | None,
        now: datetime,
    ) -> None:
        old_name = profile.display_name
        old_wake = profile.wake_phrase
        if profile.wake_phrase_custom:
            new_wake = profile.wake_phrase
        elif new_name:
            style = profile.wake_style if profile.wake_style in {"hey_name", "name_only"} else "hey_name"
            new_wake = derive_wake_phrase(new_name, style)
        else:
            new_wake = None
        profile.display_name = new_name
        profile.name_source = source if new_name else profile.name_source
        profile.wake_phrase = new_wake
        profile.version += 1
        profile.updated_at = now
        self._append_history(
            session,
            profile=profile,
            previous_name=old_name,
            new_name=new_name,
            name_source=source,
            actor=actor,
            device_id=device_id,
            channel=channel.value,
            change_kind=kind,
            now=now,
        )
        account_id, tenant_id = self._owner_ids(session, profile.user_id)
        self.audit.append(
            session,
            tenant_id=tenant_id,
            account_id=account_id,
            user_id=profile.user_id,
            assistant_id=profile.assistant_id,
            actor=actor,
            device_id=device_id,
            action="display_name_changed",
            channel=channel.value,
            old_value=_dump({"display_name": old_name, "wake_phrase": old_wake}),
            new_value=_dump({"display_name": new_name, "wake_phrase": new_wake}),
            detail=kind,
            created_at=now,
        )

    def _append_history(
        self,
        session: Session,
        *,
        profile: AssistantProfile,
        previous_name: str | None,
        new_name: str | None,
        name_source: str | None,
        actor: str,
        device_id: str | None,
        channel: str,
        change_kind: str,
        now: datetime,
    ) -> None:
        seq = (
            session.query(func.max(NameHistory.seq))
            .filter(NameHistory.assistant_id == profile.assistant_id)
            .scalar()
            or 0
        ) + 1
        session.add(
            NameHistory(
                id=str(uuid.uuid4()),
                assistant_id=profile.assistant_id,
                user_id=profile.user_id,
                seq=seq,
                previous_name=previous_name,
                new_name=new_name,
                name_source=name_source,
                actor=actor,
                device_id=device_id,
                channel=channel,
                change_kind=change_kind,
                changed_at=now,
            )
        )

    def _refusal(
        self,
        session: Session,
        profile: AssistantProfile,
        channel: InputChannel,
        authenticated: bool,
        actor: str,
        device_id: str | None,
        now: datetime,
        attempted: str,
    ) -> MutationResult | None:
        if not authenticated:
            self._audit_rejection(
                session,
                profile=profile,
                actor=actor,
                device_id=device_id,
                channel=channel,
                now=now,
                reason="not_authenticated",
                attempted=attempted,
            )
            return self._result(profile, status="rejected", reason="not_authenticated")
        if channel not in TRUSTED_CHANNELS:
            self._audit_rejection(
                session,
                profile=profile,
                actor=actor,
                device_id=device_id,
                channel=channel,
                now=now,
                reason="untrusted_channel",
                attempted=attempted,
            )
            return self._result(profile, status="rejected", reason="untrusted_channel")
        return None

    def _audit_rejection(
        self,
        session: Session,
        *,
        profile: AssistantProfile,
        actor: str,
        device_id: str | None,
        channel: InputChannel,
        now: datetime,
        reason: str,
        attempted: str,
        detail: str | None = None,
    ) -> None:
        account_id, tenant_id = self._owner_ids(session, profile.user_id)
        self.audit.append(
            session,
            tenant_id=tenant_id,
            account_id=account_id,
            user_id=profile.user_id,
            assistant_id=profile.assistant_id,
            actor=actor,
            device_id=device_id,
            action="rename_rejected",
            channel=channel.value,
            old_value=_dump(
                {"display_name": profile.display_name, "wake_phrase": profile.wake_phrase}
            ),
            new_value=_dump({"display_name": attempted}),
            detail=detail or reason,
            created_at=now,
        )

    def _applies_today(self, session: Session, assistant_id: str, now: datetime) -> int:
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        return (
            session.query(NameHistory)
            .filter(
                NameHistory.assistant_id == assistant_id,
                NameHistory.change_kind == "apply",
                NameHistory.changed_at >= start,
            )
            .count()
        )

    def _require_profile(self, session: Session, user_id: str) -> AssistantProfile:
        profile = self._find_profile(session, user_id)
        if profile is None:
            raise IdentityError("profile_missing", "This user has no assistant profile.")
        return profile

    def _find_profile(self, session: Session, user_id: str) -> AssistantProfile | None:
        return session.query(AssistantProfile).filter(AssistantProfile.user_id == user_id).one_or_none()

    def _reject_claimed_id(self, profile: AssistantProfile, claimed: str | None) -> None:
        if claimed is not None and claimed != profile.assistant_id:
            raise IdentityError(
                "invariant",
                "assistant_id does not match this account and cannot be changed.",
            )

    def _require_device_owner(self, session: Session, user_id: str, device_id: str | None) -> None:
        if device_id is None:
            return
        device = session.get(Device, device_id)
        if device is None or device.user_id != user_id:
            raise IdentityError("invariant", "That device does not belong to the authenticated user.")

    def _owner_ids(self, session: Session, user_id: str) -> tuple[str, str]:
        user = session.get(User, user_id)
        if user is None:
            raise IdentityError("profile_missing", "Unknown user.")
        account = session.get(Account, user.account_id)
        if account is None:
            raise IdentityError("profile_missing", "Unknown account.")
        return account.id, account.tenant_id

    def _verdict_result(self, verdict: NameVerdict) -> MutationResult:
        return MutationResult(
            status="rejected",
            reason=verdict.reason,
            assistant_id=None,
            display_name=None,
            wake_phrase=None,
            name_source=None,
            version=None,
            message=verdict.message,
            alternatives=list(verdict.alternatives),
            category=verdict.category,
        )

    def _result(
        self,
        profile: AssistantProfile,
        *,
        status: str,
        reason: str | None = None,
        message: str | None = None,
        alternatives: list[str] | None = None,
        category: str | None = None,
    ) -> MutationResult:
        return MutationResult(
            status=status,
            reason=reason,
            assistant_id=profile.assistant_id,
            display_name=profile.display_name,
            wake_phrase=profile.wake_phrase,
            name_source=profile.name_source,
            version=profile.version,
            message=message,
            alternatives=alternatives,
            category=category,
        )


def _applied_message(profile: AssistantProfile) -> str | None:
    if profile.display_name:
        return f"Done. From now on, I'm {profile.display_name}."
    return None


def _verdict_detail(verdict: NameVerdict) -> str:
    if verdict.category:
        return f"{verdict.reason}:{verdict.category}"
    return verdict.reason or "invalid_name"


def _source_for(channel: InputChannel) -> str:
    if channel == InputChannel.USER_VOICE:
        return NameSource.USER_OVERRIDE_VOICE.value
    return NameSource.USER_TYPED.value


def _dump(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
