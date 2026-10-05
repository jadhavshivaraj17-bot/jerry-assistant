"""Spec section 6, test 9: wake phrase quality, options, and a custom override."""

from datetime import timedelta

from fastapi.testclient import TestClient

from app.domain import InputChannel
from app.main import create_app
from app.seed import seed_account
from app.services.voice_profile import VoiceProfileService
from app.services.wake_phrase import WakePhraseService
from app.settings import Settings
from tests.conftest import NOW
from tests.snapshots import security_bytes


def test_spec6_9_hey_name_is_the_default_and_the_bare_name_is_offered(world):
    wakes = WakePhraseService()
    hey = wakes.assess("Hey Nova", style="hey_name")
    bare = wakes.assess("Nova", style="name_only")
    assert hey.ok is True
    assert hey.risk == "low"
    assert hey.blocked is False
    assert bare.ok is True
    assert bare.risk == "low"

    options = wakes.options("Nova")
    assert options["recommended"] == "hey_name"
    assert [item["phrase"] for item in options["options"]] == ["Hey Nova", "Nova"]

    voices = VoiceProfileService(world.svc, wakes)
    applied = voices.set_wake(
        world.db,
        user_id=world.seed.user_id,
        actor=world.seed.user_id,
        now=NOW,
        style="hey_name",
        device_id=world.seed.phone_device_id,
    )
    assert applied["status"] == "applied"
    assert applied["wake_phrase"] == "Hey Atlas"
    assert applied["wake_style"] == "hey_name"
    assert applied["wake_phrase_custom"] is False


def test_spec6_9_short_names_warn_and_can_be_kept(world):
    wakes = WakePhraseService()
    short = wakes.assess("Hey Jo")
    assert short.ok is False
    assert short.blocked is False
    assert short.risk == "high"
    assert any(item["code"] == "short_name" for item in short.warnings)

    bare = wakes.assess("Jo")
    assert bare.ok is False
    assert bare.risk == "high"
    assert bare.blocked is False

    voices = VoiceProfileService(world.svc, wakes)
    refused = voices.set_wake(
        world.db,
        user_id=world.seed.user_id,
        actor=world.seed.user_id,
        now=NOW,
        style="custom",
        phrase="Hey Jo",
        device_id=world.seed.phone_device_id,
    )
    assert refused["status"] == "rejected"
    assert world.svc.get_profile(world.db, user_id=world.seed.user_id).wake_phrase == "Hey Atlas"

    kept = voices.set_wake(
        world.db,
        user_id=world.seed.user_id,
        actor=world.seed.user_id,
        now=NOW,
        style="custom",
        phrase="Hey Jo",
        accept_risk=True,
        device_id=world.seed.phone_device_id,
    )
    assert kept["status"] == "applied"
    assert kept["wake_phrase"] == "Hey Jo"
    assert kept["wake_phrase_custom"] is True
    assert kept["risk"] == "high"


def test_spec6_9_other_assistants_and_everyday_words_are_blocked(world):
    wakes = WakePhraseService()
    before = security_bytes(world.db)
    for phrase in ("Hey Siri", "Alexa", "OK Google", "Okay"):
        verdict = wakes.assess(phrase)
        assert verdict.ok is False
        assert verdict.blocked is True
        assert verdict.risk == "high"
        kept = wakes.accept(phrase, style="custom", accept_risk=True)
        assert kept.ok is False
        assert kept.blocked is True

    siri = wakes.assess("Hey Siri")
    assert any(item["code"] == "other_assistant" for item in siri.warnings)
    okay = wakes.assess("Okay")
    assert any(item["code"] == "common_word" for item in okay.warnings)

    medium = wakes.assess("Okay Atlas")
    assert medium.ok is True
    assert medium.blocked is False
    assert medium.risk == "medium"
    assert any(item["code"] == "false_trigger" for item in medium.warnings)

    near = wakes.assess("Sir")
    assert near.blocked is False
    assert near.risk == "medium"
    assert any(item["code"] == "similar_wake" for item in near.warnings)

    alex = wakes.assess("Alex")
    assert alex.ok is True
    assert alex.blocked is False
    assert alex.risk == "low"

    voices = VoiceProfileService(world.svc, wakes)
    rejected = voices.set_wake(
        world.db,
        user_id=world.seed.user_id,
        actor=world.seed.user_id,
        now=NOW,
        style="custom",
        phrase="Hey Siri",
        accept_risk=True,
        device_id=world.seed.phone_device_id,
    )
    assert rejected["status"] == "rejected"
    profile = world.svc.get_profile(world.db, user_id=world.seed.user_id)
    assert profile.wake_phrase == "Hey Atlas"
    assert security_bytes(world.db) == before


def test_spec6_9_name_only_regenerates_and_custom_survives_rename(world):
    voices = VoiceProfileService(world.svc)
    named = voices.set_wake(
        world.db,
        user_id=world.seed.user_id,
        actor=world.seed.user_id,
        now=NOW,
        style="name_only",
        device_id=world.seed.phone_device_id,
    )
    assert named["wake_phrase"] == "Atlas"
    assert named["wake_phrase_custom"] is False

    renamed = world.svc.apply_display_name(
        world.db,
        user_id=world.seed.user_id,
        new_name="Nova",
        channel=InputChannel.USER_TEXT,
        authenticated=True,
        actor=world.seed.user_id,
        now=NOW + timedelta(minutes=1),
        device_id=world.seed.phone_device_id,
    )
    assert renamed.wake_phrase == "Nova"

    custom = voices.set_wake(
        world.db,
        user_id=world.seed.user_id,
        actor=world.seed.user_id,
        now=NOW + timedelta(minutes=2),
        style="custom",
        phrase="Okay Atlas",
        device_id=world.seed.phone_device_id,
    )
    assert custom["status"] == "applied"
    assert custom["wake_phrase"] == "Okay Atlas"
    again = world.svc.apply_display_name(
        world.db,
        user_id=world.seed.user_id,
        new_name="Echo",
        channel=InputChannel.USER_TEXT,
        authenticated=True,
        actor=world.seed.user_id,
        now=NOW + timedelta(minutes=3),
        device_id=world.seed.phone_device_id,
    )
    assert again.wake_phrase == "Okay Atlas"
    profile = world.svc.get_profile(world.db, user_id=world.seed.user_id)
    assert profile.display_name == "Echo"
    assert profile.wake_phrase_custom is True
    assert profile.wake_style == "custom"


def test_wake_api_checks_and_stores_a_phrase(tmp_path):
    app = create_app(Settings(database_url=f"sqlite:///{tmp_path / 'wake.db'}"))
    with TestClient(app) as client:
        session = app.state.session_factory()
        seeded = seed_account(session, now=NOW)
        session.commit()
        session.close()
        headers = {"Authorization": f"Bearer {seeded.token}"}
        created = client.post("/v1/identity/profile", headers=headers, json={})
        assert created.status_code == 200
        named = client.post(
            "/v1/identity/name/apply",
            headers=headers,
            json={"display_name": "Nova", "device_id": seeded.phone_device_id},
        )
        assert named.status_code == 200
        assert named.json()["wake_phrase"] == "Hey Nova"

        checked = client.post("/v1/identity/wake/check", headers=headers, json={"phrase": "Hey Siri"})
        assert checked.status_code == 200
        assert checked.json()["blocked"] is True
        assert checked.json()["ok"] is False

        options = client.post("/v1/identity/wake/options", headers=headers, json={"phrase": ""})
        assert options.status_code == 200
        assert options.json()["recommended"] == "hey_name"
        assert options.json()["options"][0]["phrase"] == "Hey Nova"

        blocked = client.post(
            "/v1/identity/wake",
            headers=headers,
            json={"style": "custom", "phrase": "Alexa", "accept_risk": True, "device_id": seeded.phone_device_id},
        )
        assert blocked.status_code == 422
        assert blocked.json()["wake_phrase"] == "Hey Nova"

        chosen = client.post(
            "/v1/identity/wake",
            headers=headers,
            json={"style": "name_only", "device_id": seeded.phone_device_id},
        )
        assert chosen.status_code == 200
        assert chosen.json()["wake_phrase"] == "Nova"
        assert chosen.json()["wake_phrase_custom"] is False
