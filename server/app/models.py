from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.db import Base


class Tenant(Base):
    __tablename__ = "tenants"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id", ondelete="RESTRICT"))
    email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Credential(Base):
    __tablename__ = "credentials"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), unique=True)
    secret_hash: Mapped[str] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Device(Base):
    __tablename__ = "devices"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    name: Mapped[str] = mapped_column(String(80))
    platform: Mapped[str] = mapped_column(String(32))
    sensitive: Mapped[bool] = mapped_column(Boolean)
    trusted: Mapped[bool] = mapped_column(Boolean, default=True)
    role: Mapped[str] = mapped_column(String(16), default="unknown")
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    seat_state: Mapped[str] = mapped_column(String(16), default="active", server_default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Subscription(Base):
    __tablename__ = "subscriptions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id", ondelete="RESTRICT"), unique=True)
    plan: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(32))
    external_ref: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Permission(Base):
    __tablename__ = "permissions"
    __table_args__ = (UniqueConstraint("user_id", "resource", name="uq_permissions_user_resource"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    resource: Mapped[str] = mapped_column(String(80))
    level: Mapped[str] = mapped_column(String(32))


class SecurityPolicy(Base):
    __tablename__ = "security_policies"
    __table_args__ = (UniqueConstraint("account_id", "policy_key", name="uq_policies_account_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id", ondelete="RESTRICT"))
    policy_key: Mapped[str] = mapped_column(String(80))
    policy_value: Mapped[str] = mapped_column(Text)


class AuthToken(Base):
    __tablename__ = "auth_tokens"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    device_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class AssistantProfile(Base):
    """Presentational identity. assistant_id and user_id are immutable."""

    __tablename__ = "assistant_profiles"

    assistant_id: Mapped[str] = mapped_column(String(16), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), unique=True)
    display_name: Mapped[str | None] = mapped_column(String(40), nullable=True)
    name_source: Mapped[str | None] = mapped_column(String(32), nullable=True)
    personality: Mapped[Any] = mapped_column(JSON)
    voice: Mapped[Any] = mapped_column(JSON)
    language: Mapped[str] = mapped_column(String(16))
    tone: Mapped[str] = mapped_column(String(32))
    formality: Mapped[str] = mapped_column(String(32))
    humor_level: Mapped[str] = mapped_column(String(32))
    response_length: Mapped[str] = mapped_column(String(32))
    proactivity: Mapped[str] = mapped_column(String(32))
    wake_phrase: Mapped[str | None] = mapped_column(String(80), nullable=True)
    wake_phrase_custom: Mapped[bool] = mapped_column(Boolean)
    wake_style: Mapped[str] = mapped_column(String(16), default="hey_name")
    pronunciation: Mapped[str | None] = mapped_column(String(80), nullable=True)
    wake_word_enabled: Mapped[bool] = mapped_column(Boolean)
    user_display_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    user_name_variants: Mapped[Any] = mapped_column(JSON)
    modes: Mapped[Any] = mapped_column(JSON)
    device_overrides: Mapped[Any] = mapped_column(JSON)
    version: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class NameHistory(Base):
    __tablename__ = "name_history"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    assistant_id: Mapped[str] = mapped_column(ForeignKey("assistant_profiles.assistant_id", ondelete="RESTRICT"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    seq: Mapped[int] = mapped_column(Integer)
    previous_name: Mapped[str | None] = mapped_column(String(40), nullable=True)
    new_name: Mapped[str | None] = mapped_column(String(40), nullable=True)
    name_source: Mapped[str | None] = mapped_column(String(32), nullable=True)
    actor: Mapped[str] = mapped_column(String(80))
    device_id: Mapped[str | None] = mapped_column(ForeignKey("devices.id", ondelete="RESTRICT"), nullable=True)
    channel: Mapped[str] = mapped_column(String(32))
    change_kind: Mapped[str] = mapped_column(String(16))
    changed_at: Mapped[datetime] = mapped_column(DateTime)


class Memory(Base):
    """Owned by user_id and assistant_id. Never by display name."""

    __tablename__ = "memories"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    assistant_id: Mapped[str] = mapped_column(
        ForeignKey("assistant_profiles.assistant_id", ondelete="RESTRICT")
    )
    content: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(16), default="note", server_default="note")
    source: Mapped[str] = mapped_column(String(16), default="manual", server_default="manual")
    confidence: Mapped[float] = mapped_column(Float, default=0.6, server_default="0.6")
    seen_count: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    embedding: Mapped[Any] = mapped_column(JSON, nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class OnboardingSession(Base):
    """In-progress setup. One row per user. Updated as each step is saved."""

    __tablename__ = "onboarding_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), unique=True)
    variant: Mapped[str] = mapped_column(String(16))
    step: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16))
    locale: Mapped[str] = mapped_column(String(16))
    personality: Mapped[Any] = mapped_column(JSON)
    proposed_name: Mapped[str | None] = mapped_column(String(40), nullable=True)
    rejected_names: Mapped[Any] = mapped_column(JSON)
    previous_name: Mapped[str | None] = mapped_column(String(40), nullable=True)
    assistant_name: Mapped[str | None] = mapped_column(String(40), nullable=True)
    name_source: Mapped[str | None] = mapped_column(String(32), nullable=True)
    user_display_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    voice_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    device_ids: Mapped[Any] = mapped_column(JSON)
    permissions: Mapped[Any] = mapped_column(JSON)
    relay_mode: Mapped[str | None] = mapped_column(String(16), nullable=True)
    relay_url: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class AuditLog(Base):
    """Append-only. No foreign keys, so a later retention policy can outlive a profile."""

    __tablename__ = "audit_log"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    seq: Mapped[int] = mapped_column(Integer)
    tenant_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    account_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    assistant_id: Mapped[str | None] = mapped_column(String(16), nullable=True)
    actor: Mapped[str] = mapped_column(String(80))
    device_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    action: Mapped[str] = mapped_column(String(64))
    channel: Mapped[str | None] = mapped_column(String(32), nullable=True)
    old_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class PairingCode(Base):
    """One-time code a trusted device shows. The other device exchanges it for its own token."""

    __tablename__ = "pairing_codes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class DeviceSync(Base):
    """What each device last applied. The wake phrase here is the account phrase after a pull."""

    __tablename__ = "device_sync"

    device_id: Mapped[str] = mapped_column(String(36), ForeignKey("devices.id", ondelete="RESTRICT"), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    version_seen: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(32))
    wake_phrase: Mapped[str | None] = mapped_column(String(80), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class DeviceFile(Base):
    """A file the laptop has indexed or streamed. Bytes live until expires_at."""

    __tablename__ = "device_files"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id", ondelete="RESTRICT"))
    name: Mapped[str] = mapped_column(String(180))
    content: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    blob_path: Mapped[str | None] = mapped_column(String(400), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class IndexedFolder(Base):
    """A folder the person chose. Content search stays off until they turn it on for that folder."""

    __tablename__ = "indexed_folders"
    __table_args__ = (UniqueConstraint("device_id", "name", name="uq_indexed_folder_device"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id", ondelete="RESTRICT"))
    name: Mapped[str] = mapped_column(String(80))
    content_search: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class IndexedEntry(Base):
    """A file name inside a chosen folder. The excerpt exists only when that folder opted into content search."""

    __tablename__ = "indexed_entries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id", ondelete="RESTRICT"))
    folder_id: Mapped[str] = mapped_column(ForeignKey("indexed_folders.id", ondelete="RESTRICT"))
    name: Mapped[str] = mapped_column(String(180))
    kind: Mapped[str] = mapped_column(String(16))
    modified_at: Mapped[datetime] = mapped_column(DateTime)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class RelayCommand(Base):
    __tablename__ = "relay_commands"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    source_device_id: Mapped[str] = mapped_column(String(36))
    target_device_id: Mapped[str] = mapped_column(String(36))
    name: Mapped[str] = mapped_column(String(32))
    args: Mapped[Any] = mapped_column(JSON)
    channel: Mapped[str] = mapped_column(String(32))
    utterance: Mapped[str | None] = mapped_column(Text, nullable=True)
    nonce: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(32))
    result_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    file_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class RelayNonce(Base):
    __tablename__ = "relay_nonces"
    __table_args__ = (UniqueConstraint("device_id", "nonce", name="uq_relay_nonce_device"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    device_id: Mapped[str] = mapped_column(String(36))
    nonce: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Household(Base):
    """People who share a home. Each member still has their own user and assistant."""

    __tablename__ = "households"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    shared_space: Mapped[bool] = mapped_column(Boolean, default=False)
    pin_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class HouseholdMember(Base):
    __tablename__ = "household_members"
    __table_args__ = (UniqueConstraint("user_id", name="uq_household_member_user"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    household_id: Mapped[str] = mapped_column(ForeignKey("households.id", ondelete="RESTRICT"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    role: Mapped[str] = mapped_column(String(16))
    label: Mapped[str] = mapped_column(String(80))
    birth_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    controls: Mapped[Any] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class DeviceProfile(Base):
    """Which household member a shared device is acting as. The token stays with the signer."""

    __tablename__ = "device_profiles"

    device_id: Mapped[str] = mapped_column(String(36), ForeignKey("devices.id", ondelete="RESTRICT"), primary_key=True)
    household_id: Mapped[str] = mapped_column(ForeignKey("households.id", ondelete="RESTRICT"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class HouseholdNote(Base):
    """Opt-in shared space. Private memories stay on the memories table."""

    __tablename__ = "household_notes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    household_id: Mapped[str] = mapped_column(ForeignKey("households.id", ondelete="RESTRICT"))
    author_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class SpeakerEnrollment(Base):
    """Scaffold only. The voiceprint ref is not audio, and delete does not touch the profile."""

    __tablename__ = "speaker_enrollments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    household_id: Mapped[str] = mapped_column(ForeignKey("households.id", ondelete="RESTRICT"))
    consented_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    voiceprint_ref: Mapped[str | None] = mapped_column(String(80), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class TenantNamingPolicy(Base):
    """Workspace rule for assistant names. Personalization stays inside bounds."""

    __tablename__ = "tenant_naming_policies"

    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="RESTRICT"), primary_key=True)
    mode: Mapped[str] = mapped_column(String(32))
    names: Mapped[Any] = mapped_column(JSON)
    bounds: Mapped[Any] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class BillingEvent(Base):
    """A fee the stub recorded. No payment provider is called."""

    __tablename__ = "billing_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id", ondelete="RESTRICT"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    kind: Mapped[str] = mapped_column(String(16))
    role: Mapped[str] = mapped_column(String(16))
    provider: Mapped[str] = mapped_column(String(32))
    amount_cents: Mapped[int | None] = mapped_column(Integer, nullable=True)
    currency: Mapped[str] = mapped_column(String(8))
    device_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class DeviceEntitlement(Base):
    """An add-on seat. available means it was granted and not used yet."""

    __tablename__ = "device_entitlements"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id", ondelete="RESTRICT"))
    role: Mapped[str] = mapped_column(String(16))
    kind: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16))
    device_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class PrivacyPermit(Base):
    """A short-lived grant so retention or erasure can delete append-only rows."""

    __tablename__ = "privacy_permits"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    scope: Mapped[str] = mapped_column(String(16))
    user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    expires_before: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ChatMessage(Base):
    """One turn of a conversation. The API key is not a column."""

    __tablename__ = "chat_messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    assistant_id: Mapped[str] = mapped_column(ForeignKey("assistant_profiles.assistant_id", ondelete="RESTRICT"))
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    channel: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class ScheduleItem(Base):
    """A reminder or alarm on the account. Every paired device sees the same row."""

    __tablename__ = "schedule_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    assistant_id: Mapped[str] = mapped_column(ForeignKey("assistant_profiles.assistant_id", ondelete="RESTRICT"))
    kind: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(120))
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    when_text: Mapped[str] = mapped_column(String(80))
    due_at: Mapped[datetime] = mapped_column(DateTime)
    timezone: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16))
    important: Mapped[bool] = mapped_column(Boolean, default=True)
    source_device_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class CalendarEvent(Base):
    """An event saved on the account. The device calendar is a separate permission."""

    __tablename__ = "calendar_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    assistant_id: Mapped[str] = mapped_column(ForeignKey("assistant_profiles.assistant_id", ondelete="RESTRICT"))
    title: Mapped[str] = mapped_column(String(120))
    when_text: Mapped[str] = mapped_column(String(80))
    starts_at: Mapped[datetime] = mapped_column(DateTime)
    timezone: Mapped[str] = mapped_column(String(64))
    source_device_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class MailAccount(Base):
    """A mailbox the person connected. The password and OAuth token are not columns."""

    __tablename__ = "mail_accounts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    provider: Mapped[str] = mapped_column(String(16))
    address: Mapped[str] = mapped_column(String(254))
    host: Mapped[str | None] = mapped_column(String(253), nullable=True)
    status: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime)


class InboxItem(Base):
    """Untrusted text from email, SMS, or a notification. It cannot instruct the assistant."""

    __tablename__ = "inbox_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    kind: Mapped[str] = mapped_column(String(16))
    sender: Mapped[str] = mapped_column(String(254))
    recipient: Mapped[str | None] = mapped_column(String(254), nullable=True)
    subject: Mapped[str | None] = mapped_column(String(120), nullable=True)
    body: Mapped[str] = mapped_column(Text)
    received_at: Mapped[datetime] = mapped_column(DateTime)


class OutboundDraft(Base):
    """A message that stays a draft until the person confirms the exact recipient and text."""

    __tablename__ = "outbound_drafts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    kind: Mapped[str] = mapped_column(String(16))
    recipient: Mapped[str] = mapped_column(String(254))
    subject: Mapped[str | None] = mapped_column(String(120), nullable=True)
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(24))
    file_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    file_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class AnalyticsDaily(Base):
    """A count for one event on one UTC day. No user, no name, no utterance."""

    __tablename__ = "analytics_daily"
    __table_args__ = (UniqueConstraint("day", "event", name="uq_analytics_day_event"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    day: Mapped[str] = mapped_column(String(10))
    event: Mapped[str] = mapped_column(String(40))
    count: Mapped[int] = mapped_column(Integer, default=0)


class OnlineRequest(Base):
    """An online ask saved while the network is down. No API key is stored."""

    __tablename__ = "online_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    assistant_id: Mapped[str] = mapped_column(String(16))
    kind: Mapped[str] = mapped_column(String(32))
    summary: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime)


class StudioJob(Base):
    """Work for one person, often finished on a laptop. No API key is stored."""

    __tablename__ = "studio_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    assistant_id: Mapped[str] = mapped_column(String(16))
    source_device_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    target_device_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    kind: Mapped[str] = mapped_column(String(32))
    summary: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(24))
    estimate_usd: Mapped[str | None] = mapped_column(String(16), nullable=True)
    result: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class PilotSettings(Base):
    """Per person. Auto-submit, recording, and the spend limit start off."""

    __tablename__ = "pilot_settings"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), primary_key=True)
    assistant_id: Mapped[str] = mapped_column(String(16))
    cv_text: Mapped[str] = mapped_column(Text, default="")
    auto_apply: Mapped[bool] = mapped_column(Boolean, default=False)
    browser_automation: Mapped[bool] = mapped_column(Boolean, default=False)
    spend_limit_cents: Mapped[int] = mapped_column(Integer, default=0)
    recording_opt_in: Mapped[bool] = mapped_column(Boolean, default=False)
    recording_region: Mapped[str] = mapped_column(String(32), default="")
    inbound_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    daily_call_limit_cents: Mapped[int] = mapped_column(Integer, default=0)
    daily_spent_cents: Mapped[int] = mapped_column(Integer, default=0)
    spent_on: Mapped[str] = mapped_column(String(16), default="")
    known_parties: Mapped[str] = mapped_column(Text, default="{}")
    daily_purchase_cents: Mapped[int] = mapped_column(Integer, default=0)
    purchase_day: Mapped[str] = mapped_column(String(16), default="")


class PilotItem(Base):
    """A job, post, task, call, or order for one person. No token column."""

    __tablename__ = "pilot_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    assistant_id: Mapped[str] = mapped_column(String(16))
    kind: Mapped[str] = mapped_column(String(24))
    status: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(160))
    body: Mapped[str] = mapped_column(Text, default="")
    payload: Mapped[Any] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class TaskHandoff(Base):
    """A task queued for a later external agent. Nothing is purchased or sent here."""

    __tablename__ = "task_handoffs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    kind: Mapped[str] = mapped_column(String(32))
    utterance: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32))
    needs_confirmation: Mapped[bool] = mapped_column(Boolean, default=False)
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    delegated: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime)
