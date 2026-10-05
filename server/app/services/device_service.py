"""Whether shut down and restart are allowed. They stay off until Settings turns them on."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.models import AssistantProfile
from app.services.identity_service import IdentityService


def device_power_enabled(profile: AssistantProfile) -> bool:
    modes = profile.modes if isinstance(profile.modes, dict) else {}
    device = modes.get("device") if isinstance(modes, dict) else None
    if not isinstance(device, dict):
        return False
    return device.get("power") is True


class DeviceService:
    def __init__(self, identity: IdentityService):
        self.identity = identity

    def power(self, session: Session, *, user_id: str) -> dict:
        profile = self.identity.get_profile(session, user_id=user_id)
        return {"power": device_power_enabled(profile)}

    def set_power(self, session: Session, *, user_id: str, enabled: bool, now: datetime) -> dict:
        profile = self.identity.get_profile(session, user_id=user_id)
        modes = dict(profile.modes or {})
        device = dict(modes.get("device") or {}) if isinstance(modes.get("device"), dict) else {}
        device["power"] = bool(enabled)
        modes["device"] = device
        profile.modes = modes
        profile.version += 1
        profile.updated_at = now
        session.flush()
        return {"power": device_power_enabled(profile)}
