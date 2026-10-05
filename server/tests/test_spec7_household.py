"""Household separation, wake collisions, child limits, and tenant naming policy."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.config_loader import load_json
from app.domain import InputChannel
from app.errors import IdentityError
from app.main import create_app
from app.models import AssistantProfile, Memory, Permission, SpeakerEnrollment
from app.services.account_service import AccountService
from app.services.command_envelope import sign_envelope
from app.services.household_service import HouseholdService
from app.services.identity_service import IdentityService
from app.services.tenant_policy import name_policy_message
from app.services.voice_profile import VoiceProfileService
from app.settings import Settings
from tests.snapshots import security_bytes

NOW = datetime(2026, 10, 5, 15, 0, 0)


def _home(db):
    identity = IdentityService()
    accounts = AccountService(identity)
    owner = accounts.register(
        db,
        email="alex@example.com",
        password="correct-horse",
        device_name="Phone",
        platform="android",
        now=NOW,
    )
    household = HouseholdService(identity)
    created = household.create_household(db, owner_user_id=owner["user_id"], name="Morgan", now=NOW)
    return identity, household, owner, created


def test_relay_limit_is_fifty_megabytes_for_twenty_four_hours():
    limits = load_json("config/relay.json")
    assert limits["max_file_bytes"] == 50 * 1024 * 1024
    assert limits["retention_hours"] == 24


def test_spec7_7_identities_memories_and_permissions_stay_separate(db):
    identity, household, owner, created = _home(db)
    partner = household.add_member(db, actor_user_id=owner["user_id"], label="Asha", role="adult", now=NOW)
    assert partner["assistant_id"] != owner["assistant_id"]
    assert partner["user_id"] != owner["user_id"]

    identity.apply_display_name(
        db,
        user_id=owner["user_id"],
        new_name="Nova",
        channel=InputChannel.SETTINGS,
        authenticated=True,
        actor=owner["user_id"],
        now=NOW,
    )
    identity.apply_display_name(
        db,
        user_id=partner["user_id"],
        new_name="Kai",
        channel=InputChannel.SETTINGS,
        authenticated=True,
        actor=owner["user_id"],
        now=NOW,
    )
    owner_profile = identity.get_profile(db, user_id=owner["user_id"])
    partner_profile = identity.get_profile(db, user_id=partner["user_id"])
    assert owner_profile.display_name == "Nova"
    assert partner_profile.display_name == "Kai"
    assert owner_profile.assistant_id != partner_profile.assistant_id

    household.add_memory(db, actor_user_id=owner["user_id"], content="Alex prefers a short briefing.", now=NOW)
    with pytest.raises(IdentityError) as denied:
        household.list_memories(db, actor_user_id=partner["user_id"], subject_user_id=owner["user_id"])
    assert denied.value.code == "invariant"
    visible = household.list_memories(db, actor_user_id=owner["user_id"], subject_user_id=owner["user_id"])
    assert visible["memories"][0]["content"] == "Alex prefers a short briefing."
    assert visible["memories"][0]["assistant_id"] == owner["assistant_id"]
    assert household.list_memories(db, actor_user_id=partner["user_id"], subject_user_id=partner["user_id"])["memories"] == []

    db.add(
        Permission(
            id="perm-owner-send",
            user_id=owner["user_id"],
            resource="skills.files.send",
            level="deny",
        )
    )
    db.flush()
    assert household.command_allowed(db, user_id=owner["user_id"], command_name="send_file") is False
    assert household.command_allowed(db, user_id=partner["user_id"], command_name="send_file") is True

    before = security_bytes(db)
    switched = household.switch_profile(
        db,
        actor_user_id=owner["user_id"],
        device_id=owner["device_id"],
        member_user_id=partner["user_id"],
        now=NOW,
    )
    assert switched["assistant_id"] == partner["assistant_id"]
    assert switched["user_id"] == partner["user_id"]
    assert household.active_user_id(db, device_id=owner["device_id"], fallback_user_id=owner["user_id"]) == partner["user_id"]
    assert security_bytes(db) == before

    with pytest.raises(IdentityError) as shared:
        household.add_shared_note(db, actor_user_id=owner["user_id"], content="Grocery list", now=NOW)
    assert "opted in" in str(shared.value)
    household.set_shared_space(db, actor_user_id=owner["user_id"], enabled=True, now=NOW)
    household.add_shared_note(db, actor_user_id=owner["user_id"], content="Grocery list", now=NOW)
    notes = household.list_shared_notes(db, actor_user_id=partner["user_id"])
    assert notes["notes"][0]["content"] == "Grocery list"
    private = db.query(Memory).filter(Memory.user_id == owner["user_id"]).all()
    assert all(item.content != "Grocery list" for item in private)
    assert household.list_memories(db, actor_user_id=partner["user_id"], subject_user_id=partner["user_id"])["memories"] == []


def test_wake_phrase_collision_between_household_members(db):
    identity, household, owner, _created = _home(db)
    partner = household.add_member(db, actor_user_id=owner["user_id"], label="Asha", role="adult", now=NOW)
    identity.apply_display_name(
        db,
        user_id=owner["user_id"],
        new_name="Nova",
        channel=InputChannel.SETTINGS,
        authenticated=True,
        actor=owner["user_id"],
        now=NOW,
    )
    identity.apply_display_name(
        db,
        user_id=partner["user_id"],
        new_name="Kai",
        channel=InputChannel.SETTINGS,
        authenticated=True,
        actor=owner["user_id"],
        now=NOW,
    )
    voices = VoiceProfileService(identity)
    applied = voices.set_wake(db, user_id=owner["user_id"], actor=owner["user_id"], now=NOW, style="hey_name")
    assert applied["status"] == "applied"
    assert applied["wake_phrase"] == "Hey Nova"
    collided = voices.set_wake(
        db,
        user_id=partner["user_id"],
        actor=owner["user_id"],
        now=NOW,
        style="custom",
        phrase="Hey Nova",
    )
    assert collided["status"] == "rejected"
    assert "already uses" in collided["message"]
    assert identity.get_profile(db, user_id=partner["user_id"]).wake_phrase != "Hey Nova"
    kept = voices.set_wake(db, user_id=partner["user_id"], actor=owner["user_id"], now=NOW, style="hey_name")
    assert kept["status"] == "applied"
    assert kept["wake_phrase"] == "Hey Kai"


def test_child_profile_blocks_restricted_personalities_and_risky_commands(db):
    identity, household, owner, _created = _home(db)
    with pytest.raises(IdentityError) as blocked:
        household.add_member(
            db,
            actor_user_id=owner["user_id"],
            label="Anika",
            role="child",
            birth_year=2018,
            personality=["Humorous"],
            now=NOW,
        )
    assert blocked.value.code == "child_restricted"
    child = household.add_member(
        db,
        actor_user_id=owner["user_id"],
        label="Anika",
        role="adult",
        birth_year=2018,
        personality=["Calm"],
        now=NOW,
    )
    assert child["role"] == "child"
    assert child["assistant_id"] != owner["assistant_id"]
    with pytest.raises(IdentityError) as personality:
        identity.update_personalization(
            db,
            user_id=child["user_id"],
            fields={"personality": ["Energetic"]},
            channel=InputChannel.SETTINGS,
            authenticated=True,
            actor=owner["user_id"],
            now=NOW,
            reauthenticated=True,
        )
    assert personality.value.code == "child_restricted"
    assert identity.get_profile(db, user_id=child["user_id"]).personality == ["Calm"]
    assert household.command_allowed(db, user_id=child["user_id"], command_name="open_url") is False
    assert household.command_allowed(db, user_id=child["user_id"], command_name="open_app") is False
    assert household.command_allowed(db, user_id=child["user_id"], command_name="send_file") is False
    assert household.command_allowed(db, user_id=child["user_id"], command_name="find_file") is True
    identity.apply_display_name(
        db,
        user_id=child["user_id"],
        new_name="Luma",
        channel=InputChannel.SETTINGS,
        authenticated=True,
        actor=owner["user_id"],
        now=NOW,
    )
    voices = VoiceProfileService(identity)
    parent_wake = voices.set_wake(db, user_id=child["user_id"], actor=owner["user_id"], now=NOW, style="hey_name")
    assert parent_wake["status"] == "applied"
    child_wake = voices.set_wake(
        db,
        user_id=child["user_id"],
        actor=child["user_id"],
        now=NOW,
        style="custom",
        phrase="Hey Luma",
    )
    assert child_wake["status"] == "rejected"
    assert "parent" in child_wake["message"]
    renamed = identity.apply_display_name(
        db,
        user_id=child["user_id"],
        new_name="Pip",
        channel=InputChannel.SETTINGS,
        authenticated=True,
        actor=child["user_id"],
        now=NOW,
    )
    assert renamed.status == "rejected"
    assert renamed.reason == "child_restricted"
    assert identity.get_profile(db, user_id=child["user_id"]).display_name == "Luma"
    blocked_name = identity.apply_display_name(
        db,
        user_id=child["user_id"],
        new_name="Alexa",
        channel=InputChannel.SETTINGS,
        authenticated=True,
        actor=owner["user_id"],
        now=NOW,
    )
    assert blocked_name.status == "rejected"
    assert blocked_name.reason == "blocked_name"
    household.switch_profile(
        db,
        actor_user_id=owner["user_id"],
        device_id=owner["device_id"],
        member_user_id=child["user_id"],
        now=NOW,
    )
    with pytest.raises(IdentityError) as locked:
        household.switch_profile(
            db,
            actor_user_id=owner["user_id"],
            device_id=owner["device_id"],
            member_user_id=owner["user_id"],
            now=NOW,
            parent_confirmed=False,
        )
    assert locked.value.code == "child_restricted"
    with pytest.raises(IdentityError) as missing_pin:
        household.switch_profile(
            db,
            actor_user_id=owner["user_id"],
            device_id=owner["device_id"],
            member_user_id=owner["user_id"],
            now=NOW,
            parent_confirmed=True,
        )
    assert missing_pin.value.code == "child_restricted"
    household.set_parent_pin(db, actor_user_id=owner["user_id"], pin="2468", now=NOW)
    with pytest.raises(IdentityError):
        household.switch_profile(
            db,
            actor_user_id=owner["user_id"],
            device_id=owner["device_id"],
            member_user_id=owner["user_id"],
            now=NOW,
            parent_confirmed=True,
            parent_pin="0000",
        )
    back = household.switch_profile(
        db,
        actor_user_id=owner["user_id"],
        device_id=owner["device_id"],
        member_user_id=owner["user_id"],
        now=NOW,
        parent_confirmed=True,
        parent_pin="2468",
    )
    assert back["user_id"] == owner["user_id"]


def test_tenant_policy_keeps_personalization_inside_bounds(db):
    identity, household, owner, _created = _home(db)
    with pytest.raises(IdentityError) as unsafe:
        household.set_naming_policy(
            db,
            actor_user_id=owner["user_id"],
            mode="required_name",
            names=["Alexa"],
            bounds={},
            now=NOW,
        )
    assert unsafe.value.code == "naming_policy"
    household.set_naming_policy(
        db,
        actor_user_id=owner["user_id"],
        mode="required_name",
        names=["Nova"],
        bounds={"humor_level": ["low", "medium"]},
        now=NOW,
    )
    rejected = identity.apply_display_name(
        db,
        user_id=owner["user_id"],
        new_name="Kai",
        channel=InputChannel.SETTINGS,
        authenticated=True,
        actor=owner["user_id"],
        now=NOW,
    )
    assert rejected.status == "rejected"
    assert rejected.reason == "naming_policy"
    applied = identity.apply_display_name(
        db,
        user_id=owner["user_id"],
        new_name="Nova",
        channel=InputChannel.SETTINGS,
        authenticated=True,
        actor=owner["user_id"],
        now=NOW,
    )
    assert applied.status == "applied"
    with pytest.raises(IdentityError) as humor:
        identity.update_personalization(
            db,
            user_id=owner["user_id"],
            fields={"humor_level": "high"},
            channel=InputChannel.SETTINGS,
            authenticated=True,
            actor=owner["user_id"],
            now=NOW,
            reauthenticated=True,
        )
    assert humor.value.code == "naming_policy"
    tone = identity.update_personalization(
        db,
        user_id=owner["user_id"],
        fields={"tone": "warm"},
        channel=InputChannel.SETTINGS,
        authenticated=True,
        actor=owner["user_id"],
        now=NOW,
        reauthenticated=True,
    )
    assert tone.status == "applied"
    assert identity.get_profile(db, user_id=owner["user_id"]).tone == "warm"
    assert identity.get_profile(db, user_id=owner["user_id"]).humor_level == "medium"
    assert name_policy_message(db, owner["user_id"], "Kai", flags={"tenant_naming_policy": False}) is None

    household.set_naming_policy(
        db,
        actor_user_id=owner["user_id"],
        mode="allowlist",
        names=["Nova", "Kai"],
        bounds={},
        now=NOW,
    )
    outside = identity.apply_display_name(
        db,
        user_id=owner["user_id"],
        new_name="Orion",
        channel=InputChannel.SETTINGS,
        authenticated=True,
        actor=owner["user_id"],
        now=NOW,
    )
    assert outside.reason == "naming_policy"
    assert identity.get_profile(db, user_id=owner["user_id"]).display_name == "Nova"


def test_speaker_recognition_needs_consent_and_deletes_separately(db):
    identity, household, owner, _created = _home(db)
    with pytest.raises(IdentityError) as off:
        household.enroll_speaker(db, user_id=owner["user_id"], consent=True, now=NOW)
    assert off.value.code == "feature_disabled"
    flagged = HouseholdService(identity, flags={"speaker_recognition": True})
    with pytest.raises(IdentityError) as consent:
        flagged.enroll_speaker(db, user_id=owner["user_id"], consent=False, now=NOW)
    assert "explicit yes" in str(consent.value)
    enrolled = flagged.enroll_speaker(db, user_id=owner["user_id"], consent=True, now=NOW)
    assert enrolled["voiceprint_ref"] == "pending"
    profile_id = identity.get_profile(db, user_id=owner["user_id"]).assistant_id
    memory = household.add_memory(db, actor_user_id=owner["user_id"], content="Keep this.", now=NOW)
    flagged.delete_speaker(db, user_id=owner["user_id"], now=NOW)
    assert flagged.speaker_rows(db, user_id=owner["user_id"]) == []
    stored = db.get(SpeakerEnrollment, enrolled["id"])
    assert stored.deleted_at == NOW
    assert stored.voiceprint_ref is None
    assert identity.get_profile(db, user_id=owner["user_id"]).assistant_id == profile_id
    assert db.get(Memory, memory["id"]).content == "Keep this."
    assert db.get(AssistantProfile, profile_id) is not None


def test_streamed_file_respects_the_limit_and_expires(db, tmp_path):
    identity = IdentityService()
    accounts = AccountService(identity)
    owner = accounts.register(
        db,
        email="files@example.com",
        password="correct-horse",
        device_name="Phone",
        platform="android",
        now=NOW,
    )
    code = accounts.create_pairing_code(db, user_id=owner["user_id"], now=NOW)
    laptop = accounts.pair(db, code=code["code"], device_name="Laptop", platform="macos", now=NOW)
    from app.models import Device, DeviceFile
    from app.services.relay_service import RelayService

    relay_dir = tmp_path / "relay"
    relay = RelayService(identity, relay_dir=str(relay_dir), max_file_bytes=32, retention_hours=24)
    computer = db.get(Device, laptop["device_id"])
    with pytest.raises(IdentityError) as over:
        relay.store_bytes(db, device=computer, name="big.bin", chunks=[b"x" * 40], now=NOW)
    assert over.value.code == "invalid_action"
    assert list(relay_dir.iterdir()) == [] if relay_dir.exists() else True
    stored = relay.store_bytes(db, device=computer, name="note.txt", chunks=[b"hello ", b"there"], now=NOW)
    assert stored["size_bytes"] == 11
    assert relay.purge_expired(db, NOW + timedelta(hours=23)) == 0
    blob = next(relay_dir.iterdir())
    assert blob.read_bytes() == b"hello there"
    assert relay.purge_expired(db, NOW + timedelta(hours=24)) == 1
    assert not blob.exists()
    assert db.get(DeviceFile, stored["file_id"]) is None


def _envelope(token, **kwargs):
    body = {
        "command_id": kwargs["command_id"],
        "name": kwargs["name"],
        "args": kwargs["args"],
        "source_device_id": kwargs["source"],
        "target_device_id": kwargs["target"],
        "channel": "user_text",
        "nonce": kwargs["nonce"],
        "issued_at": datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0).isoformat(),
        "utterance": kwargs["utterance"],
    }
    body["signature"] = sign_envelope(token, body)
    return body


def test_api_streams_a_sent_file_and_opens_a_household(tmp_path):
    app = create_app(Settings(database_url=f"sqlite:///{tmp_path / 'house.db'}", relay_dir=str(tmp_path / "relay")))
    with TestClient(app) as client:
        phone = client.post(
            "/v1/auth/register",
            json={"email": "house@example.com", "password": "correct-horse", "device_name": "Phone", "platform": "android"},
        ).json()
        phone_headers = {"Authorization": f"Bearer {phone['token']}"}
        created = client.post("/v1/household", headers=phone_headers, json={"name": "Morgan"})
        assert created.status_code == 200
        assert created.json()["members"][0]["assistant_id"] == phone["assistant_id"]
        child = client.post(
            "/v1/household/members",
            headers=phone_headers,
            json={"label": "Anika", "role": "child", "birth_year": 2018, "personality": ["Calm"]},
        )
        assert child.status_code == 200
        assert child.json()["role"] == "child"
        assert child.json()["assistant_id"] != phone["assistant_id"]

        ticket = client.post("/v1/auth/pairing-codes", headers=phone_headers).json()
        laptop = client.post(
            "/v1/auth/pair",
            json={"code": ticket["code"], "device_name": "Laptop", "platform": "macos"},
        ).json()
        laptop_headers = {"Authorization": f"Bearer {laptop['token']}"}
        uploaded = client.post(
            "/v1/relay/files?name=note.txt",
            headers={**laptop_headers, "content-type": "application/octet-stream"},
            content=b"quarterly notes",
        )
        assert uploaded.status_code == 200
        sent = client.post(
            "/v1/relay/commands",
            headers=phone_headers,
            json=_envelope(
                phone["token"],
                command_id="cmd-send",
                name="send_file",
                args={"name": "note.txt"},
                source=phone["device_id"],
                target=laptop["device_id"],
                utterance="Send note.txt to my phone.",
                nonce="nonce-send-1",
            ),
        )
        assert sent.status_code == 200
        assert sent.json()["status"] == "awaiting_confirmation"
        assert client.post("/v1/relay/commands/cmd-send/confirm", headers=laptop_headers).status_code == 200
        ran = client.post("/v1/relay/commands/cmd-send/execute", headers=laptop_headers)
        assert ran.status_code == 200
        assert ran.json()["result"] == "Sent note.txt to your phone."
        streamed = client.get(f"/v1/relay/files/{ran.json()['file_id']}/stream", headers=phone_headers)
        assert streamed.status_code == 200
        assert streamed.content == b"quarterly notes"
