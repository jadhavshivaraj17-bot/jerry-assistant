"""Export, reset, erasure, retention, and privacy-safe counts.

Name history and the audit log stay append-only for ordinary writes. A permit
row is what allows a retention purge or an account erasure to delete them.
Counts never store an email, a name, an assistant id, or an utterance.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config_loader import load_json
from app.errors import IdentityError
from app.models import (
    AnalyticsDaily,
    AssistantProfile,
    AuditLog,
    AuthToken,
    BillingEvent,
    Credential,
    Device,
    DeviceEntitlement,
    DeviceFile,
    DeviceProfile,
    DeviceSync,
    CalendarEvent,
    ChatMessage,
    InboxItem,
    MailAccount,
    OutboundDraft,
    HouseholdMember,
    HouseholdNote,
    Memory,
    NameHistory,
    OnlineRequest,
    OnboardingSession,
    PilotItem,
    PilotSettings,
    PairingCode,
    PrivacyPermit,
    RelayCommand,
    ScheduleItem,
    SpeakerEnrollment,
    StudioJob,
    Subscription,
    User,
)
from app.services.identity_service import IdentityService, profile_view

_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_EVENTS = frozenset(
    {
        "app_opened",
        "setup_finished",
        "sign_in",
        "relay_chosen",
        "command_failed",
        "export_requested",
        "reset_personality",
        "reset_everything",
        "erase_requested",
    }
)


def load_privacy() -> dict:
    return load_json("config/privacy.json")


def load_failures() -> dict:
    return load_json("config/failures.json")


class PrivacyService:
    def __init__(self, identity: IdentityService) -> None:
        self.identity = identity

    def export(self, session: Session, *, user_id: str, now: datetime) -> dict:
        user = session.get(User, user_id)
        if user is None:
            raise IdentityError("not_authenticated", "That email or password is wrong.")
        profile = self.identity.find_profile(session, user_id=user_id)
        history = (
            session.query(NameHistory)
            .filter(NameHistory.user_id == user_id)
            .order_by(NameHistory.seq.asc())
            .all()
        )
        memories = session.query(Memory).filter(Memory.user_id == user_id).order_by(Memory.created_at.asc()).all()
        devices = session.query(Device).filter(Device.user_id == user_id).order_by(Device.created_at.asc()).all()
        conversation = (
            session.query(ChatMessage)
            .filter(ChatMessage.user_id == user_id)
            .order_by(ChatMessage.created_at.asc())
            .all()
        )
        schedule = (
            session.query(ScheduleItem)
            .filter(ScheduleItem.user_id == user_id)
            .order_by(ScheduleItem.due_at.asc())
            .all()
        )
        calendar = (
            session.query(CalendarEvent)
            .filter(CalendarEvent.user_id == user_id)
            .order_by(CalendarEvent.starts_at.asc())
            .all()
        )
        self._count(session, "export_requested", now)
        return {
            "exported_at": now.isoformat(timespec="seconds"),
            "account": {"email": user.email},
            "profile": profile_view(profile) if profile else None,
            "name_history": [
                {
                    "previous_name": row.previous_name,
                    "new_name": row.new_name,
                    "change_kind": row.change_kind,
                    "changed_at": row.changed_at.isoformat(timespec="seconds"),
                }
                for row in history
            ],
            "memories": [{"id": row.id, "content": row.content} for row in memories],
            "devices": [
                {"id": row.id, "name": row.name, "platform": row.platform, "role": row.role} for row in devices
            ],
            "conversation": [
                {"role": row.role, "content": row.content, "created_at": row.created_at.isoformat(timespec="seconds")}
                for row in conversation
            ],
            "schedule": [
                {"id": row.id, "kind": row.kind, "title": row.title, "due_at": row.due_at.isoformat(timespec="seconds")}
                for row in schedule
            ],
            "calendar": [
                {"id": row.id, "title": row.title, "starts_at": row.starts_at.isoformat(timespec="seconds")}
                for row in calendar
            ],
            "mailboxes": [
                {"provider": row.provider, "address": row.address, "status": row.status}
                for row in session.query(MailAccount).filter(MailAccount.user_id == user_id).all()
            ],
            "inbox": [
                {"kind": row.kind, "sender": row.sender, "subject": row.subject}
                for row in session.query(InboxItem).filter(InboxItem.user_id == user_id).all()
            ],
            "drafts": [
                {"kind": row.kind, "recipient": row.recipient, "status": row.status}
                for row in session.query(OutboundDraft).filter(OutboundDraft.user_id == user_id).all()
            ],
        }

    def reset_personality(self, session: Session, *, user_id: str, confirmation: str, now: datetime) -> dict:
        self._confirm(confirmation, "reset")
        profile = self.identity.get_profile(session, user_id=user_id)
        before = list(profile.personality or [])
        profile.personality = []
        profile.tone = "neutral"
        profile.formality = "medium"
        profile.humor_level = "medium"
        profile.response_length = "medium"
        profile.proactivity = "medium"
        profile.version += 1
        profile.updated_at = now
        self._audit(session, profile, user_id, now, "personality_reset", ",".join(before))
        self._count(session, "reset_personality", now)
        session.flush()
        return {
            "assistant_id": profile.assistant_id,
            "personality": [],
            "memories": session.query(Memory).filter(Memory.user_id == user_id).count(),
            "message": "Personality reset. Memories are unchanged.",
        }

    def reset_everything(self, session: Session, *, user_id: str, confirmation: str, now: datetime) -> dict:
        self._confirm(confirmation, "reset")
        profile = self.identity.get_profile(session, user_id=user_id)
        previous = profile.display_name
        profile.display_name = None
        profile.name_source = None
        profile.personality = []
        profile.voice = {"voice_id": "default", "speed": 1.0, "pitch": 1.0}
        profile.tone = "neutral"
        profile.formality = "medium"
        profile.humor_level = "medium"
        profile.response_length = "medium"
        profile.proactivity = "medium"
        profile.wake_phrase = None
        profile.wake_phrase_custom = False
        profile.wake_style = "hey_name"
        profile.pronunciation = None
        profile.user_display_name = None
        profile.device_overrides = []
        profile.modes = {"professional": {}, "personal": {}}
        profile.version += 1
        profile.updated_at = now
        if previous:
            self.identity._append_history(
                session,
                profile=profile,
                previous_name=previous,
                new_name=None,
                name_source=None,
                actor=user_id,
                device_id=None,
                channel="settings",
                change_kind="reset",
                now=now,
            )
        removed = session.query(Memory).filter(Memory.user_id == user_id).delete(synchronize_session=False)
        session.query(OnlineRequest).filter(OnlineRequest.user_id == user_id).delete(synchronize_session=False)
        session.query(StudioJob).filter(StudioJob.user_id == user_id).delete(synchronize_session=False)
        session.query(PilotItem).filter(PilotItem.user_id == user_id).delete(synchronize_session=False)
        session.query(PilotSettings).filter(PilotSettings.user_id == user_id).delete(synchronize_session=False)
        session.query(ChatMessage).filter(ChatMessage.user_id == user_id).delete(synchronize_session=False)
        session.query(ScheduleItem).filter(ScheduleItem.user_id == user_id).delete(synchronize_session=False)
        session.query(CalendarEvent).filter(CalendarEvent.user_id == user_id).delete(synchronize_session=False)
        session.query(InboxItem).filter(InboxItem.user_id == user_id).delete(synchronize_session=False)
        session.query(OutboundDraft).filter(OutboundDraft.user_id == user_id).delete(synchronize_session=False)
        session.query(MailAccount).filter(MailAccount.user_id == user_id).delete(synchronize_session=False)
        self._audit(session, profile, user_id, now, "identity_reset", f"memories:{removed}")
        self._count(session, "reset_everything", now)
        session.flush()
        return {
            "assistant_id": profile.assistant_id,
            "display_name": None,
            "memories": 0,
            "message": "The assistant was reset. The assistant id is unchanged.",
        }

    def erase(self, session: Session, *, user_id: str, confirmation: str, now: datetime) -> dict:
        self._confirm(confirmation, "erase")
        user = session.get(User, user_id)
        if user is None:
            raise IdentityError("profile_missing", "That account is already gone.")
        profile = self.identity.find_profile(session, user_id=user_id)
        assistant_id = profile.assistant_id if profile else None
        self._count(session, "erase_requested", now)
        self._with_permit(session, scope="erasure", user_id=user_id, expires_before=None, work=lambda: self._delete_append_only(session, user_id))
        self._delete_account_rows(session, user)
        self.identity.audit.append(
            session,
            tenant_id=None,
            account_id=None,
            user_id=None,
            assistant_id=None,
            actor="privacy",
            device_id=None,
            action="account_erased",
            channel="settings",
            detail="personal data removed",
            created_at=now,
        )
        session.flush()
        session.expire_all()
        return {"erased": True, "assistant_id": assistant_id, "message": "The account and its personal data were erased."}

    def purge_expired(self, session: Session, *, now: datetime) -> dict:
        rules = load_privacy()
        audit_before = now - timedelta(days=int(rules["audit_days"]))
        history_before = now - timedelta(days=int(rules["name_history_days"]))
        audit_removed = self._with_permit(
            session,
            scope="retention",
            user_id=None,
            expires_before=audit_before,
            work=lambda: session.query(AuditLog).filter(AuditLog.created_at < audit_before).delete(synchronize_session=False),
        )
        history_removed = self._with_permit(
            session,
            scope="retention",
            user_id=None,
            expires_before=history_before,
            work=lambda: session.query(NameHistory)
            .filter(NameHistory.changed_at < history_before)
            .delete(synchronize_session=False),
        )
        session.flush()
        return {"audit_removed": audit_removed, "name_history_removed": history_removed}

    def record_event(self, session: Session, *, event: str, now: datetime, detail: str | None = None) -> dict:
        if event not in _EVENTS or _looks_personal(event) or _looks_personal(detail):
            raise IdentityError("invalid_action", "Analytics can't include personal details.")
        self._count(session, event, now)
        session.flush()
        return {"event": event, "recorded": True}

    def _count(self, session: Session, event: str, now: datetime) -> None:
        if event not in _EVENTS:
            return
        day = now.date().isoformat()
        row = session.query(AnalyticsDaily).filter(AnalyticsDaily.day == day, AnalyticsDaily.event == event).one_or_none()
        if row is None:
            session.add(AnalyticsDaily(id=str(uuid.uuid4()), day=day, event=event, count=1))
        else:
            row.count += 1
        session.flush()

    def _confirm(self, confirmation: str, kind: str) -> None:
        rules = load_privacy()
        expected = rules["erase_confirmation"] if kind == "erase" else rules["reset_confirmation"]
        if confirmation != expected:
            raise IdentityError("confirmation_required", f"Type {expected} to confirm.")

    def _audit(self, session, profile: AssistantProfile, user_id: str, now: datetime, action: str, detail: str) -> None:
        account_id, tenant_id = self.identity._owner_ids(session, user_id)
        self.identity.audit.append(
            session,
            tenant_id=tenant_id,
            account_id=account_id,
            user_id=user_id,
            assistant_id=profile.assistant_id,
            actor=user_id,
            device_id=None,
            action=action,
            channel="settings",
            detail=detail,
            created_at=now,
        )

    def _with_permit(self, session: Session, *, scope: str, user_id: str | None, expires_before: datetime | None, work):
        permit = PrivacyPermit(id=str(uuid.uuid4()), scope=scope, user_id=user_id, expires_before=expires_before)
        session.add(permit)
        session.flush()
        try:
            return work()
        finally:
            session.delete(permit)
            session.flush()

    def _delete_append_only(self, session: Session, user_id: str) -> None:
        session.query(NameHistory).filter(NameHistory.user_id == user_id).delete(synchronize_session=False)
        session.query(AuditLog).filter(AuditLog.user_id == user_id).delete(synchronize_session=False)
        session.flush()

    def _delete_account_rows(self, session: Session, user: User) -> None:
        user_id = user.id
        device_ids = [row.id for row in session.query(Device.id).filter(Device.user_id == user_id).all()]
        session.query(Memory).filter(Memory.user_id == user_id).delete(synchronize_session=False)
        session.query(OnlineRequest).filter(OnlineRequest.user_id == user_id).delete(synchronize_session=False)
        session.query(StudioJob).filter(StudioJob.user_id == user_id).delete(synchronize_session=False)
        session.query(PilotItem).filter(PilotItem.user_id == user_id).delete(synchronize_session=False)
        session.query(PilotSettings).filter(PilotSettings.user_id == user_id).delete(synchronize_session=False)
        session.query(ChatMessage).filter(ChatMessage.user_id == user_id).delete(synchronize_session=False)
        session.query(ScheduleItem).filter(ScheduleItem.user_id == user_id).delete(synchronize_session=False)
        session.query(CalendarEvent).filter(CalendarEvent.user_id == user_id).delete(synchronize_session=False)
        session.query(InboxItem).filter(InboxItem.user_id == user_id).delete(synchronize_session=False)
        session.query(OutboundDraft).filter(OutboundDraft.user_id == user_id).delete(synchronize_session=False)
        session.query(MailAccount).filter(MailAccount.user_id == user_id).delete(synchronize_session=False)
        session.query(RelayCommand).filter(RelayCommand.user_id == user_id).delete(synchronize_session=False)
        if device_ids:
            session.query(DeviceFile).filter(DeviceFile.device_id.in_(device_ids)).delete(synchronize_session=False)
            session.query(DeviceSync).filter(DeviceSync.device_id.in_(device_ids)).delete(synchronize_session=False)
            session.query(DeviceProfile).filter(DeviceProfile.device_id.in_(device_ids)).delete(synchronize_session=False)
            for device_id in device_ids:
                session.execute(text("DELETE FROM relay_nonces WHERE device_id = :id"), {"id": device_id})
        session.query(SpeakerEnrollment).filter(SpeakerEnrollment.user_id == user_id).delete(synchronize_session=False)
        session.query(HouseholdNote).filter(HouseholdNote.author_user_id == user_id).delete(synchronize_session=False)
        memberships = session.query(HouseholdMember).filter(HouseholdMember.user_id == user_id).all()
        household_ids = {row.household_id for row in memberships}
        session.query(HouseholdMember).filter(HouseholdMember.user_id == user_id).delete(synchronize_session=False)
        from app.models import Household, Permission, TenantNamingPolicy

        session.query(Permission).filter(Permission.user_id == user_id).delete(synchronize_session=False)
        for household_id in household_ids:
            if session.query(HouseholdMember).filter(HouseholdMember.household_id == household_id).count() == 0:
                session.query(Household).filter(Household.id == household_id).delete(synchronize_session=False)
        session.query(OnboardingSession).filter(OnboardingSession.user_id == user_id).delete(synchronize_session=False)
        session.query(PairingCode).filter(PairingCode.user_id == user_id).delete(synchronize_session=False)
        session.query(AuthToken).filter(AuthToken.user_id == user_id).delete(synchronize_session=False)
        session.query(BillingEvent).filter(BillingEvent.user_id == user_id).delete(synchronize_session=False)
        session.query(Credential).filter(Credential.user_id == user_id).delete(synchronize_session=False)
        if device_ids:
            session.query(Device).filter(Device.user_id == user_id).delete(synchronize_session=False)
        session.query(AssistantProfile).filter(AssistantProfile.user_id == user_id).delete(synchronize_session=False)
        account_id = user.account_id
        session.delete(user)
        session.flush()
        if session.query(User).filter(User.account_id == account_id).count() == 0:
            session.query(DeviceEntitlement).filter(DeviceEntitlement.account_id == account_id).delete(synchronize_session=False)
            session.query(Subscription).filter(Subscription.account_id == account_id).delete(synchronize_session=False)
            from app.models import Account, SecurityPolicy, Tenant

            account = session.get(Account, account_id)
            session.query(SecurityPolicy).filter(SecurityPolicy.account_id == account_id).delete(synchronize_session=False)
            if account is not None:
                tenant_id = account.tenant_id
                session.query(TenantNamingPolicy).filter(TenantNamingPolicy.tenant_id == tenant_id).delete(
                    synchronize_session=False
                )
                session.delete(account)
                session.flush()
                tenant = session.get(Tenant, tenant_id)
                if tenant is not None:
                    session.delete(tenant)
        session.flush()


def _looks_personal(value: str | None) -> bool:
    if not value:
        return False
    if _EMAIL.search(value):
        return True
    if len(value) > 40:
        return True
    return False
