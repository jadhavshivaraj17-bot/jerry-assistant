"""Spec section 6, test 6: identity follows the account, overrides inherit, version last-write-wins."""

from datetime import datetime, timedelta

from app.domain import InputChannel
from app.services.account_service import AccountService
from app.services.identity_service import IdentityService
from app.services.sync_service import SyncService
from tests.snapshots import security_bytes

NOW = datetime(2026, 10, 5, 12, 0, 0)


def _pair(db):
    identity = IdentityService()
    accounts = AccountService(identity)
    phone = accounts.register(
        db,
        email="alex@example.com",
        password="correct-horse",
        device_name="Phone",
        platform="android",
        now=NOW,
    )
    code = accounts.create_pairing_code(db, user_id=phone["user_id"], now=NOW)
    laptop = accounts.pair(
        db,
        code=code["code"],
        device_name="Laptop",
        platform="macos",
        now=NOW + timedelta(minutes=1),
    )
    named = identity.apply_display_name(
        db,
        user_id=phone["user_id"],
        new_name="Nova",
        channel=InputChannel.USER_TEXT,
        authenticated=True,
        actor=phone["user_id"],
        now=NOW + timedelta(minutes=2),
        device_id=phone["device_id"],
    )
    return identity, accounts, phone, laptop, named


def test_spec6_6_identity_follows_the_account_and_overrides_inherit(db):
    identity, _accounts, phone, laptop, named = _pair(db)
    before = security_bytes(db)
    assert phone["assistant_id"] == laptop["assistant_id"] == named.assistant_id
    sync = SyncService(identity)
    phone_view = sync.reconcile(
        db,
        user_id=phone["user_id"],
        device_id=phone["device_id"],
        seen_version=0,
        pending=None,
        now=NOW + timedelta(minutes=3),
    )
    laptop_override = sync.reconcile(
        db,
        user_id=phone["user_id"],
        device_id=laptop["device_id"],
        seen_version=phone_view["version"],
        pending={
            "scope": "device",
            "candidate_version": phone_view["version"] + 1,
            "fields": {"response_length": "short"},
        },
        now=NOW + timedelta(minutes=4),
    )
    phone_after = sync.reconcile(
        db,
        user_id=phone["user_id"],
        device_id=phone["device_id"],
        seen_version=phone_view["version"],
        pending=None,
        now=NOW + timedelta(minutes=5),
    )
    assert phone_after["identity"]["assistant_id"] == laptop_override["identity"]["assistant_id"]
    assert phone_after["identity"]["display_name"] == "Nova"
    assert laptop_override["identity"]["display_name"] == "Nova"
    assert laptop_override["effective"]["response_length"] == "short"
    assert phone_after["effective"]["response_length"] == "medium"
    assert "response_length" in phone_after["inherited"]
    assert "wake_phrase" in phone_after["inherited"]
    assert security_bytes(db) == before


def test_spec6_6_version_last_write_wins_and_wake_phrase_propagates(db):
    identity, _accounts, phone, laptop, _named = _pair(db)
    sync = SyncService(identity)
    base = sync.reconcile(
        db,
        user_id=phone["user_id"],
        device_id=phone["device_id"],
        seen_version=0,
        pending=None,
        now=NOW + timedelta(minutes=3),
    )
    version = base["version"]
    phone_edit = sync.reconcile(
        db,
        user_id=phone["user_id"],
        device_id=phone["device_id"],
        seen_version=version,
        pending={
            "scope": "account",
            "candidate_version": version + 1,
            "fields": {"wake_phrase": "Hey Nova", "wake_style": "hey_name"},
        },
        now=NOW + timedelta(minutes=4),
    )
    assert phone_edit["applied"] == "device"
    assert phone_edit["identity"]["wake_phrase"] == "Hey Nova"
    laptop_pull = sync.reconcile(
        db,
        user_id=phone["user_id"],
        device_id=laptop["device_id"],
        seen_version=version,
        pending=None,
        now=NOW + timedelta(minutes=5),
    )
    assert laptop_pull["applied"] == "server"
    assert laptop_pull["sync"]["status"] == "in_sync"
    assert laptop_pull["sync"]["wake_phrase"] == "Hey Nova"
    assert laptop_pull["identity"]["wake_phrase"] == "Hey Nova"
    assert laptop_pull["sync"]["version_seen"] == phone_edit["version"]

    server_version = laptop_pull["version"]
    tied = sync.reconcile(
        db,
        user_id=phone["user_id"],
        device_id=laptop["device_id"],
        seen_version=version,
        pending={
            "scope": "account",
            "candidate_version": server_version,
            "fields": {"tone": "direct"},
        },
        now=NOW + timedelta(minutes=6),
    )
    assert tied["applied"] == "device"
    assert tied["version"] == server_version + 1
    assert tied["base"]["tone"] == "direct"
    assert tied["identity"]["wake_phrase"] == "Hey Nova"

    stale = sync.reconcile(
        db,
        user_id=phone["user_id"],
        device_id=phone["device_id"],
        seen_version=version,
        pending={
            "scope": "account",
            "candidate_version": version + 1,
            "fields": {"formality": "high"},
        },
        now=NOW + timedelta(minutes=7),
    )
    assert stale["applied"] == "server"
    assert stale["base"]["formality"] == "medium"
    assert stale["base"]["tone"] == "direct"
    assert stale["sync"]["wake_phrase"] == "Hey Nova"
    assert stale["version"] == tied["version"]
