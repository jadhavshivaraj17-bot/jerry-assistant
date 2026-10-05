"""Spec section 6, test 11: pronunciation override and natural voice wording."""

import pytest
from fastapi.testclient import TestClient

from app.domain import InputChannel
from app.errors import IdentityError
from app.main import create_app
from app.seed import seed_account
from app.services.voice_profile import VoiceProfileService
from app.settings import Settings
from tests.conftest import NOW
from tests.snapshots import security_bytes

ROBOTIC = ("affirmative", "acknowledged", "processing", "beep", "unit online")


def test_spec6_11_pronunciation_override_and_correction(world):
    before = security_bytes(world.db)
    renamed = world.svc.apply_display_name(
        world.db,
        user_id=world.seed.user_id,
        new_name="نور",
        channel=InputChannel.USER_TEXT,
        authenticated=True,
        actor=world.seed.user_id,
        now=NOW,
        device_id=world.seed.phone_device_id,
    )
    assert renamed.display_name == "نور"
    voices = VoiceProfileService(world.svc)
    first = voices.preview(world.db, user_id=world.seed.user_id)
    assert first["needs_pronunciation"] is True
    assert first["pronunciation"] is None
    assert first["spoken_name"] == "نور"
    assert "نور" in first["speech"]

    updated = voices.pronunciation(
        world.db,
        user_id=world.seed.user_id,
        actor=world.seed.user_id,
        now=NOW,
        pronunciation="Noor",
        device_id=world.seed.phone_device_id,
    )
    assert updated["action"] == "updated"
    assert updated["changed"] is True
    assert updated["pronunciation"] == "Noor"
    assert updated["display_name"] == "نور"
    assert updated["spoken_name"] == "Noor"
    assert "Noor" in updated["speech"]
    assert updated["needs_pronunciation"] is False
    for marker in ROBOTIC:
        assert marker not in updated["speech"].casefold()

    replay = voices.pronunciation(
        world.db,
        user_id=world.seed.user_id,
        actor=world.seed.user_id,
        now=NOW,
        utterance="say it again.",
        device_id=world.seed.phone_device_id,
    )
    assert replay["action"] == "replay"
    assert replay["changed"] is False
    assert replay["pronunciation"] == "Noor"
    assert "Noor" in replay["speech"]

    wrong = voices.pronunciation(
        world.db,
        user_id=world.seed.user_id,
        actor=world.seed.user_id,
        now=NOW,
        utterance="that's wrong",
        device_id=world.seed.phone_device_id,
    )
    assert wrong["action"] == "ask"
    assert wrong["changed"] is False
    assert wrong["prompt"] == "How should I say it?"
    assert wrong["speech"] is None
    profile = world.svc.get_profile(world.db, user_id=world.seed.user_id)
    assert profile.pronunciation == "Noor"
    assert profile.display_name == "نور"

    fixed = voices.pronunciation(
        world.db,
        user_id=world.seed.user_id,
        actor=world.seed.user_id,
        now=NOW,
        utterance="that's wrong.",
        pronunciation="Nour",
        device_id=world.seed.phone_device_id,
    )
    assert fixed["action"] == "updated"
    assert fixed["pronunciation"] == "Nour"
    assert "Nour" in fixed["speech"]
    assert profile.display_name == "نور"
    assert security_bytes(world.db) == before


def test_pronunciation_hint_may_be_forty_characters(world):
    voices = VoiceProfileService(world.svc)
    hint = "ah" + ("a" * 38)
    updated = voices.pronunciation(
        world.db,
        user_id=world.seed.user_id,
        actor=world.seed.user_id,
        now=NOW,
        pronunciation=hint,
        device_id=world.seed.phone_device_id,
    )
    assert updated["pronunciation"] == hint
    with pytest.raises(IdentityError):
        voices.pronunciation(
            world.db,
            user_id=world.seed.user_id,
            actor=world.seed.user_id,
            now=NOW,
            pronunciation="a" * 41,
            device_id=world.seed.phone_device_id,
        )


def test_voice_profile_phrases_replies_and_rejects_an_unnatural_speed(world):
    voices = VoiceProfileService(world.svc)
    with pytest.raises(IdentityError) as exc:
        voices.set_voice(
            world.db,
            user_id=world.seed.user_id,
            actor=world.seed.user_id,
            now=NOW,
            speed=1.5,
            device_id=world.seed.phone_device_id,
        )
    assert exc.value.code == "invalid_action"
    profile = world.svc.get_profile(world.db, user_id=world.seed.user_id)
    assert float(profile.voice["speed"]) == 1.0

    formal = voices.set_voice(
        world.db,
        user_id=world.seed.user_id,
        actor=world.seed.user_id,
        now=NOW,
        voice_id="warm",
        tone="warm",
        formality="high",
        humor_level="low",
        response_length="long",
        device_id=world.seed.phone_device_id,
    )
    assert formal["speech"].startswith("Hello")
    assert "straightforward" in formal["speech"]
    assert "I don't take myself too seriously" not in formal["speech"]
    for marker in ROBOTIC:
        assert marker not in formal["speech"].casefold()

    short = voices.set_voice(
        world.db,
        user_id=world.seed.user_id,
        actor=world.seed.user_id,
        now=NOW,
        formality="low",
        humor_level="high",
        response_length="short",
        device_id=world.seed.phone_device_id,
    )
    assert len(formal["speech"]) > len(short["speech"])
    assert "I don't take myself too seriously" not in short["speech"]

    humorous = voices.set_voice(
        world.db,
        user_id=world.seed.user_id,
        actor=world.seed.user_id,
        now=NOW,
        humor_level="high",
        response_length="medium",
        formality="low",
        tone="warm",
        device_id=world.seed.phone_device_id,
    )
    assert "I don't take myself too seriously" in humorous["speech"]
    assert humorous["speech"].startswith("I'm Atlas")

    profile.user_display_name = "Alex"
    direct = voices.set_voice(
        world.db,
        user_id=world.seed.user_id,
        actor=world.seed.user_id,
        now=NOW,
        tone="direct",
        formality="low",
        humor_level="low",
        response_length="medium",
        device_id=world.seed.phone_device_id,
    )
    assert direct["speech"].startswith("Hey Alex")
    assert "I'm Atlas" in direct["speech"]


def test_voice_preview_api(tmp_path):
    app = create_app(Settings(database_url=f"sqlite:///{tmp_path / 'voice.db'}"))
    with TestClient(app) as client:
        session = app.state.session_factory()
        seeded = seed_account(session, now=NOW)
        session.commit()
        session.close()
        headers = {"Authorization": f"Bearer {seeded.token}"}
        client.post("/v1/identity/profile", headers=headers, json={})
        client.post(
            "/v1/identity/name/apply",
            headers=headers,
            json={"display_name": "Nova", "device_id": seeded.phone_device_id},
        )
        too_fast = client.post(
            "/v1/identity/voice",
            headers=headers,
            json={"speed": 1.5, "device_id": seeded.phone_device_id},
        )
        assert too_fast.status_code == 400

        tuned = client.post(
            "/v1/identity/voice",
            headers=headers,
            json={
                "voice_id": "bright",
                "speed": 1.1,
                "pitch": 0.9,
                "tone": "warm",
                "formality": "high",
                "humor_level": "low",
                "response_length": "long",
                "device_id": seeded.phone_device_id,
            },
        )
        assert tuned.status_code == 200
        assert tuned.json()["speech"].startswith("Hello")
        assert "Nova" in tuned.json()["speech"]

        preview = client.get("/v1/identity/voice/preview", headers=headers)
        assert preview.status_code == 200
        assert preview.json()["voice_id"] == "bright"

        said = client.post(
            "/v1/identity/voice/pronunciation",
            headers=headers,
            json={"pronunciation": "No-vah", "device_id": seeded.phone_device_id},
        )
        assert said.status_code == 200
        assert said.json()["pronunciation"] == "No-vah"
        assert "No-vah" in said.json()["speech"]
        assert said.json()["display_name"] == "Nova"

        again = client.post(
            "/v1/identity/voice/pronunciation",
            headers=headers,
            json={"utterance": "say it again", "device_id": seeded.phone_device_id},
        )
        assert again.status_code == 200
        assert again.json()["action"] == "replay"
        assert again.json()["changed"] is False
        assert again.json()["pronunciation"] == "No-vah"

        wrong = client.post(
            "/v1/identity/voice/pronunciation",
            headers=headers,
            json={"utterance": "that's wrong", "device_id": seeded.phone_device_id},
        )
        assert wrong.status_code == 200
        assert wrong.json()["action"] == "ask"
        assert wrong.json()["prompt"] == "How should I say it?"
        assert wrong.json()["speech"] is None


def test_male_voice_is_a_selectable_label(world):
    voices = VoiceProfileService(world.svc)
    preview = voices.set_voice(
        world.db,
        user_id=world.seed.user_id,
        actor=world.seed.user_id,
        now=NOW,
        voice_id="male",
        device_id=world.seed.phone_device_id,
    )
    assert preview["voice_id"] == "male"
