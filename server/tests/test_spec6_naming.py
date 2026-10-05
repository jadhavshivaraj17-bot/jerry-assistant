"""Spec section 6, tests 1 and 4: naming diversity and the safety filter."""

import random
from dataclasses import replace
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.config_loader import load_json
from app.domain import InputChannel
from app.errors import IdentityError
from app.main import create_app
from app.models import AuditLog, NameHistory
from app.seed import seed_account
from app.services.name_catalog import load_catalog
from app.services.naming_engine import NamingEngine
from app.settings import Settings

BLOCKED = (
    "Alexa",
    "Siri",
    "Cortana",
    "Bixby",
    "Google",
    "ChatGPT",
    "Claude",
    "Gemini",
    "Copilot",
)


def _apply(world, name, minutes):
    return world.svc.apply_display_name(
        world.db,
        user_id=world.seed.user_id,
        new_name=name,
        channel=InputChannel.SETTINGS,
        authenticated=True,
        actor=world.seed.user_id,
        device_id=world.seed.phone_device_id,
        now=world.now + timedelta(minutes=minutes),
    )


def test_spec6_1_independent_suggestions_are_not_one_shared_name():
    catalog = load_catalog()
    names = []
    for seed in range(100):
        engine = NamingEngine(catalog=catalog, rng=random.Random(seed))
        names.append(engine.suggest(personalities=["Calm"]))
    assert len(set(names)) >= 8
    assert set(names) <= set(catalog.pool)
    assert names.count("Jerry") < len(names)

    calm = NamingEngine(catalog=catalog, rng=random.Random(0))
    assert set(calm.weight_map(["Calm"], None, set()).values()) == {1}
    assert set(calm.weight_map("Highly proactive", None, set()).values()) == {1}
    assert "default" not in catalog.pool


def test_spec6_1_rejection_memory_and_no_immediate_repeat():
    engine = NamingEngine(rng=random.Random(7))
    previous = None
    rejected: list[str] = []
    for _ in range(8):
        name = engine.suggest(
            personalities="Friendly Executive",
            previous=previous,
            rejected=rejected,
        )
        assert name
        if previous is not None:
            assert name.casefold() != previous.casefold()
        assert name.casefold() not in {item.casefold() for item in rejected}
        rejected.append(name)
        previous = name
    assert len(set(rejected)) == 8


def test_friendly_executive_weights_and_locale_overlay():
    engine = NamingEngine(rng=random.Random(1))
    assert engine.parse_personalities("Friendly Executive") == ["Friendly", "Executive"]
    assert engine.parse_personalities("Highly proactive") == ["Highly proactive"]
    weights = engine.weight_map("Friendly Executive", None, set())
    assert weights["Buddy"] == 4
    assert weights["Max"] == 4
    assert weights["Leo"] == 3
    assert weights["Atlas"] == 1

    solo = NamingEngine(catalog=replace(engine.catalog, combinations_allowed=False))
    assert solo.parse_personalities("Friendly Executive") == ["Friendly"]

    arabic = engine.weight_map([], "ar-SA", set())
    assert arabic["نور"] == engine.catalog.locale_bonus
    assert engine.locale_names("ar-AE") == ("نور", "ليان", "سما")
    assert engine.locale_names("hi-IN") == engine.locale_names("hi")
    assert engine.locale_names("zz") == ()


def test_blocked_names_are_never_suggested_even_from_the_pool():
    catalog = load_catalog()
    poisoned = replace(catalog, pool=catalog.pool + ("Alexa",))
    for seed in range(40):
        engine = NamingEngine(catalog=poisoned, rng=random.Random(seed))
        assert engine.suggest().casefold() != "alexa"
        assert "Alexa" not in engine.weight_map(None, None, set())


def test_empty_pool_after_rejections_has_no_suggestion():
    engine = NamingEngine(rng=random.Random(0))
    assert engine.suggest(rejected=list(engine.catalog.pool)) is None


def test_turning_enforcement_off_is_config():
    catalog = replace(load_catalog(), blocklist_enforced=False)
    verdict = NamingEngine(catalog=catalog).evaluate("Alexa")
    assert verdict.ok is True
    assert verdict.name == "Alexa"


def test_spec6_4_trademark_names_are_rejected_with_alternatives(world):
    original = world.created.assistant_id
    configured = tuple(load_json("config/names/blocklist.json")["trademark_confusing"])
    assert configured == BLOCKED
    for offset, name in enumerate(configured, start=1):
        result = _apply(world, name, offset)
        assert result.status == "rejected"
        assert result.reason == "blocked_name"
        assert result.category == "trademark_confusing"
        assert result.assistant_id == original
        assert result.display_name == "Atlas"
        assert result.wake_phrase == "Hey Atlas"
        assert result.alternatives
        assert name.casefold() not in {item.casefold() for item in result.alternatives}
        assert name.casefold() in result.message.casefold()
        assert "I can be" in result.message
    profile = world.svc.get_profile(world.db, user_id=world.seed.user_id)
    assert profile.display_name == "Atlas"
    assert profile.assistant_id == original
    applies = (
        world.db.query(NameHistory)
        .filter(NameHistory.change_kind == "apply")
        .count()
    )
    assert applies == 0
    detail = (
        world.db.query(AuditLog)
        .filter(AuditLog.action == "rename_rejected")
        .order_by(AuditLog.created_at.desc())
        .first()
    )
    assert detail.detail == "blocked_name:trademark_confusing"


def test_spec6_4_compact_match_blocks_spaced_and_hyphenated_forms(world):
    for raw in ("ChatGPT", "chatgpt", "chat gpt", "chat-gpt", "Chat GPT"):
        verdict = world.svc.validate_name(raw)
        assert verdict.ok is False
        assert verdict.reason == "blocked_name"
        assert verdict.category == "trademark_confusing"
    for allowed in ("Alex", "Sirius", "Nova"):
        verdict = world.svc.validate_name(allowed)
        assert verdict.ok is True
        assert verdict.name == allowed


def test_spec6_4_utterance_and_create_use_the_same_filter(world, db):
    spoken = world.svc.handle_utterance(
        world.db,
        user_id=world.seed.user_id,
        text="Your name is Siri.",
        channel=InputChannel.USER_TEXT,
        authenticated=True,
        actor=world.seed.user_id,
        device_id=world.seed.phone_device_id,
        now=world.now + timedelta(minutes=1),
    )
    assert spoken.status == "rejected"
    assert spoken.reason == "blocked_name"
    assert spoken.display_name == "Atlas"
    assert spoken.assistant_id == world.created.assistant_id

    other = seed_account(db, now=world.now)
    created = world.svc.create_profile(
        db,
        user_id=other.user_id,
        actor=other.user_id,
        now=world.now,
        display_name="Claude",
        name_source="user_typed",
        device_id=other.phone_device_id,
    )
    assert created.status == "rejected"
    assert created.reason == "blocked_name"
    assert created.assistant_id is None
    assert world.svc.find_profile(db, user_id=other.user_id) is None

    typed = world.svc.create_profile(
        db,
        user_id=other.user_id,
        actor=other.user_id,
        now=world.now,
        display_name="Meera",
        name_source="user_typed",
        device_id=other.phone_device_id,
    )
    assert typed.status == "created"
    assert typed.display_name == "Meera"


def test_other_blocklist_categories_explain_themselves():
    catalog = load_catalog()
    custom = replace(
        catalog,
        blocked={
            **catalog.blocked,
            "offensive": ("Nasty",),
            "culturally_insensitive": ("Taboo",),
            "real_person_impersonation": ("Pat Example",),
        },
    )
    engine = NamingEngine(catalog=custom, rng=random.Random(2))
    offensive = engine.evaluate("Nasty")
    assert offensive.category == "offensive"
    assert offensive.message.startswith("I won't use Nasty.")
    insensitive = engine.evaluate("Taboo")
    assert "isn't a respectful name" in insensitive.message
    impersonation = engine.evaluate("Pat Example")
    assert impersonation.message.startswith("I can't pretend to be Pat Example.")
    assert impersonation.alternatives


def test_choose_another_does_not_apply_and_confirmation_is_only_for_a_rename(world):
    suggestion = world.svc.suggest_names(
        personalities=["Professional"],
        rejected=["Atlas"],
        previous="Orion",
        current="Atlas",
    )
    assert suggestion["status"] == "suggested"
    assert suggestion["names"]
    assert suggestion["names"][0] not in {"Atlas", "Orion"}
    assert suggestion["message"].startswith("How about ")
    assert suggestion["config"]["blocklist"] == 2
    assert world.svc.get_profile(world.db, user_id=world.seed.user_id).display_name == "Atlas"

    with pytest.raises(IdentityError) as exc:
        world.svc.suggest_names(rejected=list(load_catalog().pool))
    assert exc.value.code == "no_name_available"

    same = _apply(world, "atlas", 1)
    assert same.status == "unchanged"
    assert same.reason == "same_name"
    assert same.display_name == "Atlas"
    assert same.message is None

    applied = _apply(world, "Nova", 2)
    assert applied.status == "applied"
    assert applied.message == "Done. From now on, I'm Nova."

    tone = world.svc.update_personalization(
        world.db,
        user_id=world.seed.user_id,
        fields={"tone": "warm"},
        channel=InputChannel.SETTINGS,
        authenticated=True,
        actor=world.seed.user_id,
        now=world.now + timedelta(minutes=3),
        reauthenticated=False,
        device_id=world.seed.phone_device_id,
    )
    assert tone.status == "applied"
    assert tone.message is None
    assert tone.display_name == "Nova"


def test_undo_restores_a_stored_name_without_the_blocklist(world):
    _apply(world, "Nova", 1)

    def reject_everything(raw):
        from app.services.safety_filter import NameVerdict

        return NameVerdict(
            ok=False,
            name=None,
            reason="blocked_name",
            category="trademark_confusing",
            message=f"{raw} is blocked.",
        )

    world.svc.namer.filter.judge = reject_everything
    restored = world.svc.undo_last_rename(
        world.db,
        user_id=world.seed.user_id,
        channel=InputChannel.SETTINGS,
        authenticated=True,
        actor=world.seed.user_id,
        device_id=world.seed.phone_device_id,
        now=world.now + timedelta(minutes=2),
    )
    assert restored.status == "applied"
    assert restored.display_name == "Atlas"
    assert restored.message == "Done. From now on, I'm Atlas."


def test_api_suggest_validate_and_blocked_create(tmp_path):
    app = create_app(Settings(database_url=f"sqlite:///{tmp_path / 'api.db'}"))
    with TestClient(app) as client:
        session = app.state.session_factory()
        seeded = seed_account(session, now=world_now())
        session.commit()
        session.close()
        headers = {"Authorization": f"Bearer {seeded.token}"}

        assert client.post("/v1/identity/name/suggest", json={"personalities": ["Calm"]}).status_code == 401

        exhausted = client.post(
            "/v1/identity/name/suggest",
            headers=headers,
            json={"rejected": load_json("config/names/pool.json")["names"]},
        )
        assert exhausted.status_code == 409
        assert exhausted.json()["error"] == "no_name_available"

        suggested = client.post(
            "/v1/identity/name/suggest",
            headers=headers,
            json={"personalities": ["Calm"], "count": 3, "rejected": ["Nova"]},
        )
        assert suggested.status_code == 200
        body = suggested.json()
        assert len(body["names"]) == 3
        assert "Nova" not in body["names"]
        assert body["config"]["locales"] == 1

        validated = client.post(
            "/v1/identity/name/validate",
            headers=headers,
            json={"display_name": "Siri"},
        )
        assert validated.status_code == 200
        assert validated.json()["ok"] is False
        assert validated.json()["reason"] == "blocked_name"
        assert validated.json()["alternatives"]

        allowed = client.post(
            "/v1/identity/name/validate",
            headers=headers,
            json={"display_name": "  'Kai'  "},
        )
        assert allowed.status_code == 200
        assert allowed.json()["ok"] is True
        assert allowed.json()["normalized"] == "Kai"

        blocked = client.post(
            "/v1/identity/profile",
            headers=headers,
            json={"display_name": "Alexa"},
        )
        assert blocked.status_code == 422
        assert blocked.json()["reason"] == "blocked_name"
        assert client.get("/v1/identity/profile", headers=headers).status_code == 404

        created = client.post("/v1/identity/profile", headers=headers, json={})
        assert created.status_code == 200
        renamed = client.post(
            "/v1/identity/name/apply",
            headers=headers,
            json={"display_name": "Copilot"},
        )
        assert renamed.status_code == 422
        assert renamed.json()["display_name"] is None
        assert renamed.json()["assistant_id"] == created.json()["assistant_id"]


def world_now():
    from datetime import datetime

    return datetime(2026, 10, 5, 8, 0, 0)
