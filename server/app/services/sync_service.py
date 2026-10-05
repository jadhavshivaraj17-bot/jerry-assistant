"""Multi-device identity sync.

The assistant belongs to the account, so every trusted device sees the same
assistant id, display name, and wake phrase. A device may override a few
presentation fields; anything it does not override is inherited from the base.
When two offline edits meet, the higher version wins. An equal version is a
tie, and the edit that arrives last wins by becoming the next version.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.errors import IdentityError
from app.models import AssistantProfile, Device, DeviceSync
from app.services.identity_service import IdentityService, profile_view
from app.services.wake_phrase import WakePhraseService

_ACCOUNT_FIELDS = frozenset(
    {
        "tone",
        "formality",
        "humor_level",
        "response_length",
        "proactivity",
        "language",
        "wake_phrase",
        "wake_style",
    }
)
_OVERRIDE_FIELDS = frozenset(
    {
        "tone",
        "formality",
        "humor_level",
        "response_length",
        "proactivity",
        "language",
        "wake_word_enabled",
        "voice",
    }
)


class SyncService:
    def __init__(self, identity: IdentityService, wakes: WakePhraseService | None = None) -> None:
        self.identity = identity
        self.wakes = wakes or WakePhraseService()

    def reconcile(
        self,
        session: Session,
        *,
        user_id: str,
        device_id: str,
        seen_version: int,
        pending: dict | None,
        now: datetime,
    ) -> dict:
        device = self._device(session, user_id, device_id)
        profile = self.identity.get_profile(session, user_id=user_id)
        applied = "none"
        if pending:
            applied = self._apply_pending(session, profile, device, pending, now)
        elif seen_version < profile.version:
            applied = "server"
        self._status(session, device, profile, now, applied)
        session.flush()
        return self._view(session, profile, device, applied)

    def _apply_pending(self, session, profile: AssistantProfile, device: Device, pending: dict, now: datetime) -> str:
        try:
            candidate = int(pending.get("candidate_version"))
        except (TypeError, ValueError) as exc:
            raise IdentityError("invalid_action", "A pending edit needs a version number.") from exc
        scope = pending.get("scope")
        fields = pending.get("fields")
        if scope not in {"account", "device"} or not isinstance(fields, dict) or not fields:
            raise IdentityError("invalid_action", "Say whether this edit is for the account or this device.")
        if candidate > profile.version:
            self._write(profile, device, scope, fields)
            profile.version = candidate
            profile.updated_at = now
            return "device"
        if candidate < profile.version:
            return "server"
        self._write(profile, device, scope, fields)
        profile.version = candidate + 1
        profile.updated_at = now
        return "device"

    def _write(self, profile: AssistantProfile, device: Device, scope: str, fields: dict) -> None:
        if scope == "account":
            unknown = set(fields) - _ACCOUNT_FIELDS
            if unknown:
                raise IdentityError("invariant", "That field stays with the account rename path.")
            if "wake_phrase" in fields or "wake_style" in fields:
                style = str(fields.get("wake_style") or profile.wake_style or "hey_name")
                phrase = str(fields.get("wake_phrase") or profile.wake_phrase or "")
                verdict = self.wakes.accept(phrase, style=style, accept_risk=bool(fields.get("accept_risk")))
                if not verdict.ok or not verdict.phrase:
                    raise IdentityError("invalid_name", verdict.message or "That wake phrase won't sync.")
                profile.wake_phrase = verdict.phrase
                profile.wake_style = style
                profile.wake_phrase_custom = style == "custom"
            for key, value in fields.items():
                if key in {"wake_phrase", "wake_style", "accept_risk"}:
                    continue
                setattr(profile, key, value)
            return
        unknown = set(fields) - _OVERRIDE_FIELDS
        if unknown:
            raise IdentityError("invariant", "A device can override presentation only, not the shared name.")
        current = dict(profile.device_overrides or {})
        if not isinstance(profile.device_overrides, dict):
            current = {"_membership": profile.device_overrides}
        stored = dict(current.get(device.id) or {})
        stored.update(fields)
        current[device.id] = stored
        profile.device_overrides = current

    def _status(self, session, device: Device, profile: AssistantProfile, now: datetime, applied: str) -> None:
        row = session.get(DeviceSync, device.id)
        status = "in_sync" if applied in {"none", "device", "server"} else applied
        if applied == "server":
            status = "in_sync"
        if row is None:
            session.add(
                DeviceSync(
                    device_id=device.id,
                    user_id=device.user_id,
                    version_seen=profile.version,
                    status=status,
                    wake_phrase=profile.wake_phrase,
                    updated_at=now,
                )
            )
            return
        row.version_seen = profile.version
        row.status = status
        row.wake_phrase = profile.wake_phrase
        row.updated_at = now

    def _view(self, session, profile: AssistantProfile, device: Device, applied: str) -> dict:
        identity = profile_view(profile)
        effective, inherited = _effective(profile, device.id)
        sync = session.get(DeviceSync, device.id)
        return {
            "applied": applied,
            "assistant_id": profile.assistant_id,
            "version": profile.version,
            "identity": {
                "assistant_id": identity["assistant_id"],
                "display_name": identity["display_name"],
                "wake_phrase": identity["wake_phrase"],
                "wake_style": identity["wake_style"],
                "user_id": profile.user_id,
            },
            "base": {
                "tone": profile.tone,
                "formality": profile.formality,
                "humor_level": profile.humor_level,
                "response_length": profile.response_length,
                "proactivity": profile.proactivity,
                "language": profile.language,
            },
            "effective": effective,
            "inherited": inherited,
            "sync": {
                "device_id": device.id,
                "status": sync.status if sync else "in_sync",
                "version_seen": sync.version_seen if sync else profile.version,
                "wake_phrase": sync.wake_phrase if sync else profile.wake_phrase,
            },
        }

    def _device(self, session: Session, user_id: str, device_id: str) -> Device:
        device = session.get(Device, device_id)
        if device is None or device.user_id != user_id:
            raise IdentityError("invariant", "That device does not belong to this account.")
        if device.revoked_at is not None:
            raise IdentityError("device_revoked", "This device was revoked.")
        if not device.trusted:
            raise IdentityError("device_unpaired", "Pair this device before it can sync.")
        return device


def _effective(profile: AssistantProfile, device_id: str) -> tuple[dict, list[str]]:
    base = {
        "tone": profile.tone,
        "formality": profile.formality,
        "humor_level": profile.humor_level,
        "response_length": profile.response_length,
        "proactivity": profile.proactivity,
        "language": profile.language,
        "wake_phrase": profile.wake_phrase,
        "display_name": profile.display_name,
        "wake_word_enabled": profile.wake_word_enabled,
    }
    overrides = {}
    raw = profile.device_overrides
    if isinstance(raw, dict):
        stored = raw.get(device_id)
        if isinstance(stored, dict):
            overrides = stored
    merged = dict(base)
    merged.update({key: value for key, value in overrides.items() if key in _OVERRIDE_FIELDS})
    inherited = [key for key in base if key not in overrides]
    merged["inherited"] = inherited
    return merged, inherited
