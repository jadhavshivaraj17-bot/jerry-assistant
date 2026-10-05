"""Spec section 6, test 8, and the section 76.13 setup dialogue."""

import random
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.config_loader import load_json
from app.errors import IdentityError
from app.main import create_app
from app.models import NameHistory
from app.seed import seed_account
from app.services.assistant_id import ASSISTANT_ID_RE
from app.services.identity_service import IdentityService
from app.services.naming_engine import NamingEngine
from app.services.onboarding import OnboardingService
from app.settings import Settings
from tests.snapshots import security_bytes

NOW = datetime(2026, 10, 5, 9, 0, 0)
GREETING = "Nice to meet you, Alex. I'm Nova. Let's get things done."


def _fresh(db, namer=None):
    seeded = seed_account(db, now=NOW)
    identity = IdentityService(namer=namer or NamingEngine(rng=random.Random(19)))
    return seeded, OnboardingService(identity), identity


def _go(onboard, db, user_id, action, value=None, minutes=0, device_id=None):
    return onboard.submit(
        db,
        user_id=user_id,
        actor=user_id,
        now=NOW + timedelta(minutes=minutes),
        action=action,
        value=value,
        device_id=device_id,
    )


def test_spec6_8_commercial_variant_is_seven_steps():
    steps = load_json("config/onboarding.json")["variants"]["commercial"]
    assert steps[-1] == "ready"
    assert len(steps) - 1 == 7
    assert "voice" not in steps
    assert "devices" not in steps
    full = load_json("config/onboarding.json")["variants"]["full"]
    assert "voice" in full and "devices" in full and "summary" in full


def test_spec6_8_resume_keeps_rejected_names_and_does_not_apply(db):
    seeded, onboard, identity = _fresh(db)
    before = security_bytes(db)
    started = onboard.start(
        db,
        user_id=seeded.user_id,
        actor=seeded.user_id,
        now=NOW,
        variant="full",
        device_id=seeded.phone_device_id,
    )
    assert started.step == "welcome"
    assert started.assistant_id and ASSISTANT_ID_RE.fullmatch(started.assistant_id)
    _go(onboard, db, seeded.user_id, "continue", minutes=1, device_id=seeded.phone_device_id)
    proposed = _go(
        onboard,
        db,
        seeded.user_id,
        "set_personality",
        ["Futuristic"],
        minutes=2,
        device_id=seeded.phone_device_id,
    )
    assert proposed.step == "ai_name_proposal"
    assert proposed.proposal == "Nova"
    assert proposed.prompt == "How about Nova?"

    again = _go(onboard, db, seeded.user_id, "another", minutes=3, device_id=seeded.phone_device_id)
    assert again.step == "ai_name_proposal"
    assert again.proposal != "Nova"
    assert again.previous_name == "Nova"
    assert again.rejected_names == ["Nova"]
    assert again.reply == f"How about {again.proposal}?"
    profile = identity.get_profile(db, user_id=seeded.user_id)
    assert profile.display_name is None
    assert profile.assistant_id == started.assistant_id
    assert db.query(NameHistory).filter(NameHistory.change_kind == "apply").count() == 0

    resumed = OnboardingService(IdentityService()).current(db, user_id=seeded.user_id)
    assert resumed.step == "ai_name_proposal"
    assert resumed.proposal == again.proposal
    assert resumed.previous_name == "Nova"
    assert resumed.rejected_names == ["Nova"]
    assert security_bytes(db) == before

    blocked = onboard.utter(
        db,
        user_id=seeded.user_id,
        actor=seeded.user_id,
        now=NOW + timedelta(minutes=4),
        text="Alexa it is.",
        device_id=seeded.phone_device_id,
    )
    assert blocked.reason == "blocked_name"
    assert blocked.step == "ai_name_proposal"
    assert blocked.alternatives
    assert identity.get_profile(db, user_id=seeded.user_id).display_name is None
    assert "Alexa" not in blocked.alternatives


def test_spec6_8_quick_setup_uses_valid_defaults_and_a_summary_card(db):
    seeded, onboard, identity = _fresh(db)
    before = security_bytes(db)
    view = onboard.quick(
        db,
        user_id=seeded.user_id,
        actor=seeded.user_id,
        now=NOW,
        device_id=seeded.phone_device_id,
    )
    assert view.variant == "quick"
    assert view.step == "user_name"
    assert view.prompt == "What would you like me to call you?"
    assert view.summary is None
    profile = identity.get_profile(db, user_id=seeded.user_id)
    assert profile.display_name
    assert profile.wake_phrase == f"Hey {profile.display_name}"

    skipped = _go(onboard, db, seeded.user_id, "skip_user_name", minutes=1, device_id=seeded.phone_device_id)
    assert skipped.step == "summary"
    assert skipped.summary is not None
    card = skipped.summary
    assert ASSISTANT_ID_RE.fullmatch(card["assistant_id"])
    assert card["display_name"]
    assert card["wake_phrase"] == f"Hey {card['display_name']}"
    assert card["name_source"] == "ai_generated"
    assert card["personality"] == ["Friendly"]
    assert card["voice"]["voice_id"] == "default"
    assert card["voice"]["label"] == "Clear"
    assert card["permissions"]["microphone"] == "later"
    assert card["permissions"]["messages"] == "confirm"
    assert card["user_display_name"] is None
    assert card["devices"][0]["id"] == seeded.phone_device_id
    verdict = identity.namer.evaluate(card["display_name"])
    assert verdict.ok is True
    assert security_bytes(db) == before

    with pytest.raises(IdentityError) as missing_relay:
        _go(onboard, db, seeded.user_id, "finish", minutes=1, device_id=seeded.phone_device_id)
    assert missing_relay.value.code == "invalid_action"
    assert "own machine" in str(missing_relay.value)
    still = onboard.current(db, user_id=seeded.user_id)
    assert still.step == "summary"
    assert still.status == "in_progress"

    chosen = _go(
        onboard,
        db,
        seeded.user_id,
        "set_relay",
        {"mode": "hosted", "url": "http://127.0.0.1:8787"},
        minutes=1,
        device_id=seeded.phone_device_id,
    )
    assert chosen.step == "summary"
    assert chosen.collected["relay_mode"] == "hosted"
    assert chosen.collected["relay_url"] == "https://relay.jerry.app"
    assert chosen.summary["relay"]["url"] == "https://relay.jerry.app"

    ready = _go(onboard, db, seeded.user_id, "finish", minutes=1, device_id=seeded.phone_device_id)
    assert ready.status == "ready"
    assert ready.step == "ready"
    assert ready.summary["display_name"] == card["display_name"]
    again = onboard.current(db, user_id=seeded.user_id)
    assert again.status == "ready"
    assert again.step == "ready"


def test_spec6_8_commercial_skips_voice_and_devices(db):
    seeded, onboard, _identity = _fresh(db)
    onboard.start(
        db,
        user_id=seeded.user_id,
        actor=seeded.user_id,
        now=NOW,
        variant="commercial",
        device_id=seeded.phone_device_id,
    )
    _go(onboard, db, seeded.user_id, "continue", minutes=1, device_id=seeded.phone_device_id)
    _go(
        onboard,
        db,
        seeded.user_id,
        "set_personality",
        "Friendly Executive",
        minutes=2,
        device_id=seeded.phone_device_id,
    )
    named = onboard.utter(
        db,
        user_id=seeded.user_id,
        actor=seeded.user_id,
        now=NOW + timedelta(minutes=3),
        text="Nova it is.",
        device_id=seeded.phone_device_id,
    )
    assert named.reply == "Nova it is."
    person = onboard.utter(
        db,
        user_id=seeded.user_id,
        actor=seeded.user_id,
        now=NOW + timedelta(minutes=4),
        text="Alex",
        device_id=seeded.phone_device_id,
    )
    assert person.step == "permissions"
    assert person.step_count == 7


def test_section_76_13_dialogue_nova_then_alex(db):
    seeded, onboard, identity = _fresh(db, NamingEngine(rng=random.Random(19)))
    original = onboard.start(
        db,
        user_id=seeded.user_id,
        actor=seeded.user_id,
        now=NOW,
        variant="full",
        device_id=seeded.phone_device_id,
    ).assistant_id
    _go(onboard, db, seeded.user_id, "continue", minutes=1, device_id=seeded.phone_device_id)
    proposal = _go(
        onboard,
        db,
        seeded.user_id,
        "set_personality",
        ["Futuristic"],
        minutes=2,
        device_id=seeded.phone_device_id,
    )
    assert proposal.proposal == "Nova"

    accepted = onboard.utter(
        db,
        user_id=seeded.user_id,
        actor=seeded.user_id,
        now=NOW + timedelta(minutes=3),
        text="Nova it is.",
        device_id=seeded.phone_device_id,
    )
    assert accepted.reply == "Nova it is."
    assert accepted.prompt == "What would you like me to call you?"
    assert accepted.step == "user_name"
    profile = identity.get_profile(db, user_id=seeded.user_id)
    assert profile.display_name == "Nova"
    assert profile.wake_phrase == "Hey Nova"
    assert profile.name_source == "ai_generated"
    assert profile.assistant_id == original

    introduced = onboard.utter(
        db,
        user_id=seeded.user_id,
        actor=seeded.user_id,
        now=NOW + timedelta(minutes=4),
        text="Alex",
        device_id=seeded.phone_device_id,
    )
    assert introduced.reply == GREETING
    assert introduced.step == "voice"
    profile = identity.get_profile(db, user_id=seeded.user_id)
    assert profile.user_display_name == "Alex"
    assert profile.assistant_id == original
    assert [accepted.reply, accepted.prompt, introduced.reply] == [
        "Nova it is.",
        "What would you like me to call you?",
        GREETING,
    ]


def test_back_returns_to_the_saved_step_without_clearing_a_name(db):
    seeded, onboard, identity = _fresh(db)
    onboard.start(db, user_id=seeded.user_id, actor=seeded.user_id, now=NOW, variant="full")
    with pytest.raises(IdentityError) as exc:
        onboard.utter(
            db,
            user_id=seeded.user_id,
            actor=seeded.user_id,
            now=NOW,
            text="Hello there",
        )
    assert exc.value.code == "invalid_action"
    _go(onboard, db, seeded.user_id, "continue", minutes=1)
    _go(onboard, db, seeded.user_id, "set_personality", ["Calm"], minutes=2)
    onboard.utter(
        db,
        user_id=seeded.user_id,
        actor=seeded.user_id,
        now=NOW + timedelta(minutes=3),
        text="Kai it is.",
    )
    back = _go(onboard, db, seeded.user_id, "back", minutes=4)
    assert back.step == "name_confirm"
    assert identity.get_profile(db, user_id=seeded.user_id).display_name == "Kai"
    earlier = _go(onboard, db, seeded.user_id, "back", minutes=5)
    assert earlier.step == "ai_name_proposal"
    assert identity.get_profile(db, user_id=seeded.user_id).display_name == "Kai"


def test_api_onboarding_resume_and_dialogue(tmp_path):
    app = create_app(Settings(database_url=f"sqlite:///{tmp_path / 'api.db'}"))
    with TestClient(app) as client:
        session = app.state.session_factory()
        seeded = seed_account(session, now=NOW)
        session.commit()
        session.close()
        headers = {"Authorization": f"Bearer {seeded.token}"}
        assert client.get("/v1/onboarding", headers=headers).status_code == 404

        started = client.post(
            "/v1/onboarding/start",
            headers=headers,
            json={"variant": "full", "device_id": seeded.phone_device_id},
        )
        assert started.status_code == 200
        assert started.json()["step"] == "welcome"
        assistant_id = started.json()["assistant_id"]

        client.post("/v1/onboarding/step", headers=headers, json={"action": "continue"})
        client.post(
            "/v1/onboarding/step",
            headers=headers,
            json={"action": "set_personality", "value": ["Futuristic"]},
        )
        blocked = client.post(
            "/v1/onboarding/utterance",
            headers=headers,
            json={"text": "Alexa it is."},
        )
        assert blocked.status_code == 422
        assert blocked.json()["reason"] == "blocked_name"
        assert blocked.json()["step"] == "ai_name_proposal"
        assert blocked.json()["collected"]["assistant_name"] is None

        accepted = client.post(
            "/v1/onboarding/utterance",
            headers=headers,
            json={"text": "Nova it is."},
        )
        assert accepted.status_code == 200
        body = accepted.json()
        assert body["reply"] == "Nova it is."
        assert body["prompt"] == "What would you like me to call you?"
        assert body["assistant_id"] == assistant_id

        resumed = client.get("/v1/onboarding", headers=headers)
        assert resumed.status_code == 200
        assert resumed.json()["step"] == "user_name"
        assert resumed.json()["collected"]["assistant_name"] == "Nova"

        introduced = client.post(
            "/v1/onboarding/utterance",
            headers=headers,
            json={"text": "Alex"},
        )
        assert introduced.status_code == 200
        assert introduced.json()["reply"] == GREETING


def test_quick_setup_can_record_the_persons_name_before_the_summary(db):
    seeded, onboard, identity = _fresh(db)
    onboard.quick(
        db,
        user_id=seeded.user_id,
        actor=seeded.user_id,
        now=NOW,
        device_id=seeded.phone_device_id,
    )
    named = onboard.utter(
        db,
        user_id=seeded.user_id,
        actor=seeded.user_id,
        now=NOW + timedelta(minutes=1),
        text="Alex",
        device_id=seeded.phone_device_id,
    )
    profile = identity.get_profile(db, user_id=seeded.user_id)
    assert named.step == "summary"
    assert named.reply == f"Nice to meet you, Alex. I'm {profile.display_name}. Let's get things done."
    assert named.summary["user_display_name"] == "Alex"


def test_person_name_allows_sixty_characters_and_skips_the_assistant_blocklist(db):
    seeded, onboard, identity = _fresh(db)
    _reach_user_name(onboard, db, seeded)
    long_name = "A" * 60
    accepted = _go(
        onboard,
        db,
        seeded.user_id,
        "set_user_name",
        long_name,
        minutes=4,
        device_id=seeded.phone_device_id,
    )
    assert accepted.reason is None
    assert identity.get_profile(db, user_id=seeded.user_id).user_display_name == long_name

    seeded_long, onboard_long, identity_long = _fresh(db)
    _reach_user_name(onboard_long, db, seeded_long)
    rejected = _go(
        onboard_long,
        db,
        seeded_long.user_id,
        "set_user_name",
        "A" * 61,
        minutes=4,
        device_id=seeded_long.phone_device_id,
    )
    assert rejected.reason == "invalid_name"
    assert rejected.step == "user_name"
    assert identity_long.get_profile(db, user_id=seeded_long.user_id).user_display_name is None

    seeded_siri, onboard_siri, identity_siri = _fresh(db)
    _reach_user_name(onboard_siri, db, seeded_siri)
    person = _go(
        onboard_siri,
        db,
        seeded_siri.user_id,
        "set_user_name",
        "Siri",
        minutes=4,
        device_id=seeded_siri.phone_device_id,
    )
    assert person.reason is None
    assert identity_siri.get_profile(db, user_id=seeded_siri.user_id).user_display_name == "Siri"
    assert identity_siri.get_profile(db, user_id=seeded_siri.user_id).display_name != "Siri"


def _reach_user_name(onboard, db, seeded):
    onboard.start(
        db,
        user_id=seeded.user_id,
        actor=seeded.user_id,
        now=NOW,
        variant="full",
        device_id=seeded.phone_device_id,
    )
    _go(onboard, db, seeded.user_id, "continue", minutes=1, device_id=seeded.phone_device_id)
    _go(
        onboard,
        db,
        seeded.user_id,
        "set_personality",
        ["Futuristic"],
        minutes=2,
        device_id=seeded.phone_device_id,
    )
    accepted = onboard.utter(
        db,
        user_id=seeded.user_id,
        actor=seeded.user_id,
        now=NOW + timedelta(minutes=3),
        text="Nova it is.",
        device_id=seeded.phone_device_id,
    )
    assert accepted.step == "user_name"
