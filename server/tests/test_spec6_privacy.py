"""Spec section 6 test 12, retention, privacy-safe counts, and relay storage."""

import json
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.config_loader import load_json
from app.domain import InputChannel
from app.errors import IdentityError
from app.main import create_app
from app.models import AnalyticsDaily, AssistantProfile, AuditLog, Memory, NameHistory
from app.services.account_service import AccountService
from app.services.billing import EXTRA_MESSAGE
from app.services.file_store import require_hosted_bucket, storage_kind
from app.services.identity_service import IdentityService
from app.services.privacy_service import PrivacyService
from app.settings import Settings
from tests.conftest import NOW
from tests.test_spec6_plans import _customer


def test_failure_catalog_and_relay_storage_modes():
    failures = load_json("config/failures.json")["states"]
    assert failures["plan_limit"]["title"] == EXTRA_MESSAGE
    assert failures["service_unreachable"]["recovery"]
    assert failures["microphone_unavailable"]["title"].startswith("This device has no microphone")
    privacy = load_json("config/privacy.json")
    assert privacy["name_history_days"] == 730
    assert privacy["audit_days"] == 365
    assert privacy["reset_confirmation"] == "RESET"
    assert privacy["erase_confirmation"] == "DELETE"
    relay = load_json("config/relay.json")
    assert relay["storage"]["self_hosted"] == "shared_disk"
    assert relay["storage"]["hosted"] == "s3"
    assert storage_kind("self_hosted") == "shared_disk"
    assert storage_kind("hosted") == "s3"
    with pytest.raises(IdentityError) as missing:
        require_hosted_bucket()
    assert "S3-compatible" in str(missing.value)


def test_spec6_12_export_reset_and_erase(db):
    identity, _accounts, phone = _customer(db, email="privacy@example.com")
    named = identity.apply_display_name(
        db,
        user_id=phone["user_id"],
        new_name="Nova",
        channel=InputChannel.SETTINGS,
        authenticated=True,
        actor=phone["user_id"],
        device_id=phone["device_id"],
        now=NOW,
    )
    memory_id = identity_memory(db, phone["user_id"], named.assistant_id)
    privacy = PrivacyService(identity)
    exported = privacy.export(db, user_id=phone["user_id"], now=NOW)
    blob = json.dumps(exported)
    assert exported["profile"]["display_name"] == "Nova"
    assert exported["profile"]["text_direction"] == "ltr"
    assert exported["memories"][0]["content"] == "Keep the morning note."
    assert "scrypt$" not in blob
    assert "secret_hash" not in blob
    assert "token_hash" not in blob

    with pytest.raises(IdentityError) as wrong:
        privacy.reset_personality(db, user_id=phone["user_id"], confirmation="reset", now=NOW)
    assert wrong.value.code == "confirmation_required"
    assert identity.get_profile(db, user_id=phone["user_id"]).personality == []
    kept = privacy.reset_personality(db, user_id=phone["user_id"], confirmation="RESET", now=NOW)
    assert kept["memories"] == 1
    assert kept["message"] == "Personality reset. Memories are unchanged."
    assert db.get(Memory, memory_id) is not None
    profile = identity.get_profile(db, user_id=phone["user_id"])
    profile.personality = ["Friendly"]
    profile.humor_level = "high"
    db.flush()
    cleared = privacy.reset_everything(db, user_id=phone["user_id"], confirmation="RESET", now=NOW + timedelta(minutes=1))
    assert cleared["assistant_id"] == named.assistant_id
    assert cleared["display_name"] is None
    assert db.query(Memory).filter(Memory.user_id == phone["user_id"]).count() == 0
    assert identity.get_profile(db, user_id=phone["user_id"]).assistant_id == named.assistant_id

    gone = privacy.erase(db, user_id=phone["user_id"], confirmation="DELETE", now=NOW + timedelta(minutes=2))
    assert gone["erased"] is True
    assert db.get(AssistantProfile, named.assistant_id) is None
    assert db.query(AuditLog).filter(AuditLog.user_id == phone["user_id"]).count() == 0
    assert db.query(NameHistory).filter(NameHistory.user_id == phone["user_id"]).count() == 0
    assert db.query(AuditLog).filter(AuditLog.action == "account_erased", AuditLog.user_id.is_(None)).count() == 1
    with pytest.raises(IdentityError):
        _accounts.sign_in(db, email="privacy@example.com", password="correct-horse", now=NOW)


def test_retention_purges_old_name_history_and_audit_only(db):
    identity, _accounts, phone = _customer(db, email="retain@example.com")
    old = NOW - timedelta(days=800)
    identity.apply_display_name(
        db,
        user_id=phone["user_id"],
        new_name="Nova",
        channel=InputChannel.SETTINGS,
        authenticated=True,
        actor=phone["user_id"],
        device_id=phone["device_id"],
        now=old,
    )
    privacy = PrivacyService(identity)
    removed = privacy.purge_expired(db, now=NOW)
    assert removed["name_history_removed"] >= 1
    assert removed["audit_removed"] >= 1
    assert db.query(NameHistory).filter(NameHistory.user_id == phone["user_id"]).count() == 0
    identity.apply_display_name(
        db,
        user_id=phone["user_id"],
        new_name="Kai",
        channel=InputChannel.SETTINGS,
        authenticated=True,
        actor=phone["user_id"],
        device_id=phone["device_id"],
        now=NOW,
    )
    privacy.purge_expired(db, now=NOW)
    assert db.query(NameHistory).filter(NameHistory.new_name == "Kai").count() == 1
    assert db.query(AuditLog).filter(AuditLog.user_id == phone["user_id"], AuditLog.created_at == NOW).count() >= 1


def test_analytics_counts_events_and_rejects_personal_details(db):
    privacy = PrivacyService(IdentityService())
    privacy.record_event(db, event="app_opened", now=NOW)
    privacy.record_event(db, event="app_opened", now=NOW)
    row = db.query(AnalyticsDaily).filter(AnalyticsDaily.event == "app_opened").one()
    assert row.count == 2
    assert row.day == "2026-10-05"
    with pytest.raises(IdentityError) as rejected:
        privacy.record_event(db, event="app_opened", detail="owner@example.com", now=NOW)
    assert "personal" in str(rejected.value)
    assert db.query(AnalyticsDaily).filter(AnalyticsDaily.event == "app_opened").one().count == 2
    with pytest.raises(IdentityError):
        privacy.record_event(db, event="owner@example.com", now=NOW)


def test_api_reset_requires_the_confirmation_word(tmp_path):
    app = create_app(Settings(database_url=f"sqlite:///{tmp_path / 'privacy.db'}"))
    with TestClient(app) as client:
        phone = client.post(
            "/v1/auth/register",
            json={
                "email": "privacy@example.com",
                "password": "correct-horse",
                "device_name": "Phone",
                "platform": "android",
            },
        ).json()
        headers = {"Authorization": f"Bearer {phone['token']}"}
        blocked = client.post("/v1/privacy/reset-personality", headers=headers, json={"confirmation": "yes"})
        assert blocked.status_code == 409
        assert blocked.json()["message"] == "Type RESET to confirm."
        done = client.post("/v1/privacy/reset-personality", headers=headers, json={"confirmation": "RESET"})
        assert done.status_code == 200
        assert done.json()["message"] == "Personality reset. Memories are unchanged."
        exported = client.get("/v1/privacy/export", headers=headers)
        assert exported.status_code == 200
        assert exported.json()["account"]["email"] == "privacy@example.com"
        catalog = client.get("/v1/privacy/failures")
        assert catalog.status_code == 200
        assert "service_unreachable" in catalog.json()["states"]


def identity_memory(db, user_id: str, assistant_id: str) -> str:
    from app.seed import attach_memory

    return attach_memory(db, user_id=user_id, assistant_id=assistant_id, content="Keep the morning note.", now=NOW)
