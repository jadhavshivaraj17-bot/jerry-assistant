"""Household members keep separate identity, memory, and permissions.

Profile changes on a shared device are explicit. Speaker recognition is a
scaffold: it stays off unless the flag is on, it requires consent, and deleting
it does not delete the profile or the memories.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime

from sqlalchemy.orm import Session

from app.config_loader import load_json
from app.domain import PERSONALIZATION_FIELDS
from app.errors import IdentityError
from app.security_hash import hash_password, secrets_match
from app.models import (
    Account,
    AssistantProfile,
    Device,
    DeviceProfile,
    Household,
    HouseholdMember,
    HouseholdNote,
    Memory,
    Permission,
    SpeakerEnrollment,
    TenantNamingPolicy,
    User,
)
from app.services.features import load_features
from app.services.identity_service import IdentityService

_ROLES = {"owner", "adult", "child"}
_POLICY_MODES = {"unrestricted", "blocklist", "allowlist", "required_name"}


class HouseholdService:
    def __init__(self, identity: IdentityService, *, flags: dict | None = None) -> None:
        self.identity = identity
        self.flags = load_features(flags)
        self.rules = load_json("config/household.json")

    def create_household(self, session: Session, *, owner_user_id: str, name: str, now: datetime) -> dict:
        self._need("household_multi_user", "Household profiles are turned off on this service.")
        owner = session.get(User, owner_user_id)
        if owner is None:
            raise IdentityError("profile_missing", "Unknown user.")
        account = session.get(Account, owner.account_id)
        if account is None:
            raise IdentityError("profile_missing", "Unknown account.")
        if session.query(Household).filter(Household.tenant_id == account.tenant_id).one_or_none() is not None:
            raise IdentityError("invariant", "This workspace already has a household.")
        if session.query(HouseholdMember).filter(HouseholdMember.user_id == owner_user_id).one_or_none() is not None:
            raise IdentityError("invariant", "This person is already in a household.")
        label = _label(name)
        household = Household(
            id=str(uuid.uuid4()),
            tenant_id=account.tenant_id,
            name=label,
            shared_space=False,
            created_at=now,
        )
        session.add(household)
        session.flush()
        member = self._member_row(
            household_id=household.id,
            user_id=owner_user_id,
            role="owner",
            label=label,
            birth_year=None,
            controls={},
            now=now,
        )
        session.add(member)
        session.flush()
        self._audit(session, owner_user_id, None, now, "household_created", household.name)
        return self._view(session, household)

    def add_member(
        self,
        session: Session,
        *,
        actor_user_id: str,
        label: str,
        role: str,
        now: datetime,
        birth_year: int | None = None,
        personality: list[str] | None = None,
    ) -> dict:
        self._need("household_multi_user", "Household profiles are turned off on this service.")
        actor = self._require_owner(session, actor_user_id)
        household = session.get(Household, actor.household_id)
        if household is None:
            raise IdentityError("profile_missing", "That household is gone.")
        role = self._role_for(role, birth_year, now)
        if role == "child":
            self._need("child_profiles", "Child profiles are turned off on this service.")
        chosen = list(personality or (["Calm"] if role == "child" else []))
        self._reject_child_personality(role, chosen)
        owner = session.get(User, actor_user_id)
        user = User(id=str(uuid.uuid4()), account_id=owner.account_id, email=None, created_at=now)
        session.add(user)
        session.flush()
        created = self.identity.create_profile(session, user_id=user.id, actor=actor_user_id, now=now)
        profile = self.identity.get_profile(session, user_id=user.id)
        profile.user_display_name = _label(label)
        profile.personality = chosen
        controls = dict(self.rules["child_controls"]) if role == "child" else {}
        member = self._member_row(
            household_id=household.id,
            user_id=user.id,
            role=role,
            label=_label(label),
            birth_year=birth_year,
            controls=controls,
            now=now,
        )
        session.add(member)
        session.flush()
        self._audit(session, actor_user_id, created.assistant_id, now, "member_added", f"{role}:{member.label}")
        return {
            "user_id": user.id,
            "assistant_id": created.assistant_id,
            "role": role,
            "label": member.label,
            "personality": chosen,
            "controls": controls,
        }

    def switch_profile(
        self,
        session: Session,
        *,
        actor_user_id: str,
        device_id: str,
        member_user_id: str,
        now: datetime,
        parent_confirmed: bool = False,
        parent_pin: str | None = None,
    ) -> dict:
        self._need("household_multi_user", "Household profiles are turned off on this service.")
        actor = self._require_member(session, actor_user_id)
        device = session.get(Device, device_id)
        if device is None or device.user_id != actor_user_id:
            raise IdentityError("invariant", "That device does not belong to the authenticated user.")
        target = self._require_member(session, member_user_id)
        if target.household_id != actor.household_id:
            raise IdentityError("invariant", "That person is not in this household.")
        current = session.get(DeviceProfile, device_id)
        if current is not None and current.user_id != member_user_id:
            active = self._require_member(session, current.user_id)
            if active.role == "child":
                if not parent_confirmed:
                    raise IdentityError("child_restricted", "Enter the parent PIN to leave this child profile.")
                self._require_parent_pin(session, actor.household_id, parent_pin)
        if current is None:
            current = DeviceProfile(
                device_id=device_id,
                household_id=actor.household_id,
                user_id=member_user_id,
                updated_at=now,
            )
            session.add(current)
        else:
            current.user_id = member_user_id
            current.updated_at = now
        session.flush()
        profile = self.identity.get_profile(session, user_id=member_user_id)
        self._audit(session, actor_user_id, profile.assistant_id, now, "profile_switched", target.label)
        return {
            "device_id": device_id,
            "user_id": member_user_id,
            "assistant_id": profile.assistant_id,
            "label": target.label,
            "role": target.role,
        }

    def set_parent_pin(self, session: Session, *, actor_user_id: str, pin: str, now: datetime) -> dict:
        member = self._require_member(session, actor_user_id)
        if member.role == "child":
            raise IdentityError("child_restricted", "A child can't set the parent PIN.")
        if not re.fullmatch(r"\d{4,8}", pin or ""):
            raise IdentityError("invalid_action", "Use a parent PIN of 4 to 8 digits.")
        household = session.get(Household, member.household_id)
        household.pin_hash = hash_password(pin)
        self._audit(session, actor_user_id, None, now, "parent_pin_set", "updated")
        session.flush()
        return {"household_id": household.id, "pin_set": True}

    def _require_parent_pin(self, session: Session, household_id: str, pin: str | None) -> None:
        household = session.get(Household, household_id)
        if household is None or not household.pin_hash:
            raise IdentityError("child_restricted", "Set a parent PIN before leaving a child profile.")
        if not pin or not secrets_match(household.pin_hash, pin):
            raise IdentityError("child_restricted", "Enter the parent PIN to leave this child profile.")

    def active_user_id(self, session: Session, *, device_id: str | None, fallback_user_id: str) -> str:
        if not device_id or not self.flags.get("household_multi_user"):
            return fallback_user_id
        row = session.get(DeviceProfile, device_id)
        if row is None:
            return fallback_user_id
        return row.user_id

    def set_shared_space(self, session: Session, *, actor_user_id: str, enabled: bool, now: datetime) -> dict:
        self._need("shared_household_space", "The shared household space is turned off on this service.")
        actor = self._require_owner(session, actor_user_id)
        household = session.get(Household, actor.household_id)
        household.shared_space = bool(enabled)
        session.flush()
        self._audit(session, actor_user_id, None, now, "shared_space_changed", "on" if enabled else "off")
        return self._view(session, household)

    def add_memory(self, session: Session, *, actor_user_id: str, content: str, now: datetime) -> dict:
        self._need("household_multi_user", "Household profiles are turned off on this service.")
        text = _note(content)
        profile = self.identity.get_profile(session, user_id=actor_user_id)
        row = Memory(
            id=str(uuid.uuid4()),
            user_id=actor_user_id,
            assistant_id=profile.assistant_id,
            content=text,
            created_at=now,
        )
        session.add(row)
        session.flush()
        return {"id": row.id, "user_id": actor_user_id, "assistant_id": profile.assistant_id, "content": text}

    def list_memories(self, session: Session, *, actor_user_id: str, subject_user_id: str) -> dict:
        if actor_user_id != subject_user_id:
            raise IdentityError("invariant", "Memories stay with the person they belong to.")
        rows = session.query(Memory).filter(Memory.user_id == subject_user_id).order_by(Memory.created_at.asc()).all()
        return {
            "memories": [
                {"id": row.id, "user_id": row.user_id, "assistant_id": row.assistant_id, "content": row.content}
                for row in rows
            ]
        }

    def add_shared_note(self, session: Session, *, actor_user_id: str, content: str, now: datetime) -> dict:
        self._need("shared_household_space", "The shared household space is turned off on this service.")
        actor = self._require_member(session, actor_user_id)
        household = session.get(Household, actor.household_id)
        if not household.shared_space:
            raise IdentityError("invariant", "This household has not opted in to a shared space.")
        text = _note(content)
        row = HouseholdNote(
            id=str(uuid.uuid4()),
            household_id=household.id,
            author_user_id=actor_user_id,
            content=text,
            created_at=now,
        )
        session.add(row)
        session.flush()
        return {"id": row.id, "author_user_id": actor_user_id, "content": text}

    def list_shared_notes(self, session: Session, *, actor_user_id: str) -> dict:
        actor = self._require_member(session, actor_user_id)
        household = session.get(Household, actor.household_id)
        if not household.shared_space:
            return {"notes": []}
        rows = (
            session.query(HouseholdNote)
            .filter(HouseholdNote.household_id == household.id)
            .order_by(HouseholdNote.created_at.asc())
            .all()
        )
        return {"notes": [{"id": row.id, "author_user_id": row.author_user_id, "content": row.content} for row in rows]}

    def set_controls(self, session: Session, *, actor_user_id: str, member_user_id: str, controls: dict, now: datetime) -> dict:
        self._need("child_profiles", "Child profiles are turned off on this service.")
        self._require_owner(session, actor_user_id)
        member = self._require_member(session, member_user_id)
        if member.role != "child":
            raise IdentityError("invariant", "Those controls are for a child profile.")
        current = dict(member.controls or {})
        for key, value in controls.items():
            if key not in self.rules["child_controls"] or not isinstance(value, bool):
                raise IdentityError("invalid_action", "That is not a child control.")
            current[key] = value
        member.controls = current
        session.flush()
        self._audit(session, actor_user_id, None, now, "child_controls_changed", member.label)
        return {"user_id": member.user_id, "controls": current}

    def set_naming_policy(
        self,
        session: Session,
        *,
        actor_user_id: str,
        mode: str,
        names: list[str],
        bounds: dict,
        now: datetime,
    ) -> dict:
        self._need("tenant_naming_policy", "Tenant naming policy is turned off on this service.")
        actor = self._require_owner(session, actor_user_id)
        if mode not in _POLICY_MODES:
            raise IdentityError("invalid_action", "That naming policy is not one of the workspace modes.")
        cleaned: list[str] = []
        for name in names:
            verdict = self.identity.namer.evaluate(name)
            if not verdict.ok or not verdict.name:
                raise IdentityError("naming_policy", verdict.message or "That name is not allowed.")
            cleaned.append(verdict.name)
        if mode == "required_name" and len(cleaned) != 1:
            raise IdentityError("naming_policy", "A required name is one name.")
        if mode == "allowlist" and not cleaned:
            raise IdentityError("naming_policy", "An allow list needs at least one name.")
        safe_bounds: dict = {}
        for key, value in (bounds or {}).items():
            if key not in PERSONALIZATION_FIELDS or key == "personality":
                raise IdentityError("invalid_action", "Those bounds are not a personalization field.")
            if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
                raise IdentityError("invalid_action", "Bounds are a list of allowed values.")
            safe_bounds[key] = list(value)
        household = session.get(Household, actor.household_id)
        policy = session.get(TenantNamingPolicy, household.tenant_id)
        if policy is None:
            policy = TenantNamingPolicy(
                tenant_id=household.tenant_id,
                mode=mode,
                names=cleaned,
                bounds=safe_bounds,
                updated_at=now,
            )
            session.add(policy)
        else:
            policy.mode = mode
            policy.names = cleaned
            policy.bounds = safe_bounds
            policy.updated_at = now
        session.flush()
        self._audit(session, actor_user_id, None, now, "naming_policy_set", mode)
        return {"mode": mode, "names": cleaned, "bounds": safe_bounds}

    def enroll_speaker(self, session: Session, *, user_id: str, consent: bool, now: datetime) -> dict:
        self._need("speaker_recognition", "Speaker recognition is turned off.")
        member = self._require_member(session, user_id)
        if not consent:
            raise IdentityError("invariant", "Speaker recognition needs an explicit yes before it stores anything.")
        row = SpeakerEnrollment(
            id=str(uuid.uuid4()),
            user_id=user_id,
            household_id=member.household_id,
            consented_at=now,
            voiceprint_ref="pending",
            deleted_at=None,
            created_at=now,
        )
        session.add(row)
        session.flush()
        self._audit(session, user_id, None, now, "speaker_enrolled", member.label)
        return {"id": row.id, "user_id": user_id, "voiceprint_ref": row.voiceprint_ref}

    def delete_speaker(self, session: Session, *, user_id: str, now: datetime) -> dict:
        self._need("speaker_recognition", "Speaker recognition is turned off.")
        rows = (
            session.query(SpeakerEnrollment)
            .filter(SpeakerEnrollment.user_id == user_id, SpeakerEnrollment.deleted_at.is_(None))
            .all()
        )
        for row in rows:
            row.deleted_at = now
            row.voiceprint_ref = None
        session.flush()
        self._audit(session, user_id, None, now, "speaker_deleted", str(len(rows)))
        return {"user_id": user_id, "deleted": len(rows)}

    def speaker_rows(self, session: Session, *, user_id: str) -> list[SpeakerEnrollment]:
        return (
            session.query(SpeakerEnrollment)
            .filter(SpeakerEnrollment.user_id == user_id, SpeakerEnrollment.deleted_at.is_(None))
            .all()
        )

    def command_allowed(self, session: Session, *, user_id: str, command_name: str) -> bool:
        message = child_command_message(session, user_id, command_name, flags=self.flags)
        if message:
            return False
        spec = load_json("config/commands.json")["commands"].get(command_name)
        if spec is None:
            return False
        row = (
            session.query(Permission)
            .filter(Permission.user_id == user_id, Permission.resource == spec["permission"])
            .one_or_none()
        )
        if row is not None and row.level == "deny":
            return False
        profile = session.query(AssistantProfile).filter(AssistantProfile.user_id == user_id).one_or_none()
        if profile is not None:
            modes = profile.modes if isinstance(profile.modes, dict) else {}
            choices = modes.get("permissions") if isinstance(modes.get("permissions"), dict) else {}
            if choices.get(spec["mode_key"]) == "deny":
                return False
        return True

    def view_for_user(self, session: Session, *, user_id: str) -> dict | None:
        member = session.query(HouseholdMember).filter(HouseholdMember.user_id == user_id).one_or_none()
        if member is None:
            return None
        household = session.get(Household, member.household_id)
        return self._view(session, household)

    def _view(self, session: Session, household: Household) -> dict:
        members = (
            session.query(HouseholdMember)
            .filter(HouseholdMember.household_id == household.id)
            .order_by(HouseholdMember.created_at.asc())
            .all()
        )
        people = []
        for member in members:
            profile = session.query(AssistantProfile).filter(AssistantProfile.user_id == member.user_id).one_or_none()
            people.append(
                {
                    "user_id": member.user_id,
                    "role": member.role,
                    "label": member.label,
                    "assistant_id": profile.assistant_id if profile else None,
                    "controls": member.controls or {},
                }
            )
        return {
            "id": household.id,
            "name": household.name,
            "shared_space": bool(household.shared_space),
            "members": people,
        }

    def _role_for(self, role: str, birth_year: int | None, now: datetime) -> str:
        if role not in _ROLES or role == "owner":
            raise IdentityError("invalid_action", "Add an adult or a child.")
        if birth_year is not None and (now.year - int(birth_year)) < int(self.rules["child_age_cutoff"]):
            return "child"
        return role

    def _reject_child_personality(self, role: str, personality: list[str]) -> None:
        if role != "child":
            return
        message = _personality_block(self.rules, personality)
        if message:
            raise IdentityError("child_restricted", message)

    def _require_owner(self, session: Session, user_id: str) -> HouseholdMember:
        member = self._require_member(session, user_id)
        if member.role != "owner":
            raise IdentityError("invariant", "Only the household owner can do that.")
        return member

    def _require_member(self, session: Session, user_id: str) -> HouseholdMember:
        member = session.query(HouseholdMember).filter(HouseholdMember.user_id == user_id).one_or_none()
        if member is None:
            raise IdentityError("profile_missing", "That person is not in a household.")
        return member

    def _member_row(self, *, household_id, user_id, role, label, birth_year, controls, now) -> HouseholdMember:
        return HouseholdMember(
            id=str(uuid.uuid4()),
            household_id=household_id,
            user_id=user_id,
            role=role,
            label=label,
            birth_year=birth_year,
            controls=controls,
            created_at=now,
        )

    def _need(self, flag: str, message: str) -> None:
        if not self.flags.get(flag):
            raise IdentityError("feature_disabled", message)

    def _audit(self, session, user_id: str, assistant_id: str | None, now: datetime, action: str, detail: str) -> None:
        account_id, tenant_id = self.identity._owner_ids(session, user_id)
        profile = session.query(AssistantProfile).filter(AssistantProfile.user_id == user_id).one_or_none()
        self.identity.audit.append(
            session,
            tenant_id=tenant_id,
            account_id=account_id,
            user_id=user_id,
            assistant_id=assistant_id or (profile.assistant_id if profile else None),
            actor=user_id,
            action=action,
            channel="settings",
            detail=detail,
            created_at=now,
        )


def child_rename_message(session: Session, user_id: str, actor: str, *, flags: dict | None = None) -> str | None:
    if not load_features(flags).get("child_profiles"):
        return None
    member = session.query(HouseholdMember).filter(HouseholdMember.user_id == user_id).one_or_none()
    if member is None or member.role != "child":
        return None
    controls = member.controls if isinstance(member.controls, dict) else {}
    if controls.get("rename") is False and actor == user_id:
        return "A parent has to approve a new name for this child profile."
    return None


def child_wake_message(session: Session, user_id: str, actor: str, *, flags: dict | None = None) -> str | None:
    if not load_features(flags).get("child_profiles"):
        return None
    member = session.query(HouseholdMember).filter(HouseholdMember.user_id == user_id).one_or_none()
    if member is None or member.role != "child":
        return None
    controls = member.controls if isinstance(member.controls, dict) else {}
    if controls.get("wake") is False and actor == user_id:
        return "A parent has to approve the wake phrase for this child profile."
    return None


def child_personality_message(session: Session, user_id: str, personality, *, flags: dict | None = None) -> str | None:
    if personality is None or not load_features(flags).get("child_profiles"):
        return None
    member = session.query(HouseholdMember).filter(HouseholdMember.user_id == user_id).one_or_none()
    if member is None or member.role != "child":
        return None
    if not isinstance(personality, list):
        return "A child profile needs a personality from the allowed list."
    return _personality_block(load_json("config/household.json"), [str(item) for item in personality])


def child_command_message(session: Session, user_id: str, command_name: str, *, flags: dict | None = None) -> str | None:
    if not load_features(flags).get("child_profiles"):
        return None
    member = session.query(HouseholdMember).filter(HouseholdMember.user_id == user_id).one_or_none()
    if member is None or member.role != "child":
        return None
    controls = member.controls if isinstance(member.controls, dict) else {}
    if controls.get(command_name) is False:
        return "A child profile cannot run that command."
    return None


def wake_collision_message(session: Session, user_id: str, phrase: str, *, flags: dict | None = None) -> str | None:
    if not load_features(flags).get("household_multi_user"):
        return None
    member = session.query(HouseholdMember).filter(HouseholdMember.user_id == user_id).one_or_none()
    if member is None:
        return None
    compact = _compact(phrase)
    if not compact:
        return None
    others = (
        session.query(HouseholdMember)
        .filter(HouseholdMember.household_id == member.household_id, HouseholdMember.user_id != user_id)
        .all()
    )
    for other in others:
        profile = session.query(AssistantProfile).filter(AssistantProfile.user_id == other.user_id).one_or_none()
        if profile is None or not profile.wake_phrase:
            continue
        if _compact(profile.wake_phrase) == compact:
            return (
                f"{other.label} already uses that wake phrase. "
                f"Try one that includes the person's name, such as Hey {profile.display_name or other.label} {member.label}."
            )
    return None


def _personality_block(rules: dict, personality: list[str]) -> str | None:
    restricted = {item.casefold() for item in rules["restricted_personalities"]}
    allowed = {item.casefold() for item in rules["allowed_personalities"]}
    for item in personality:
        folded = item.casefold()
        if folded in restricted or folded not in allowed:
            return "That personality is not available on a child profile."
    return None


def _compact(phrase: str) -> str:
    return "".join(character for character in phrase.casefold() if character.isalnum())


def _label(raw: str) -> str:
    name = (raw or "").strip()
    if not name or len(name) > 80:
        raise IdentityError("invalid_action", "Use a household name of 1–80 characters.")
    return name


def _note(raw: str) -> str:
    text = (raw or "").strip()
    if not text or len(text) > 2000:
        raise IdentityError("invalid_action", "Write a short note.")
    return text
