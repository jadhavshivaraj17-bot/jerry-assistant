"""Spec section 3.1 validation, and the non-Latin storage part of section 6 test 11."""

import unicodedata
from datetime import timedelta

from app.domain import InputChannel
from app.services.name_catalog import load_catalog
from app.services.name_text import normalize_display_name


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


def test_length_url_emoji_and_punctuation_rules(world):
    rules = world.svc.rules
    assert rules.min_length == 2
    assert rules.max_length == 20

    short = world.svc.validate_name("A")
    assert short.ok is False
    assert short.reason == "invalid_name"
    assert short.category == "length"
    assert "2–20" in short.message

    long_name = "A" * 21
    assert world.svc.validate_name(long_name).category == "length"
    assert world.svc.validate_name("A" * 20).ok is True
    assert world.svc.validate_name("Jo").name == "Jo"

    for raw in ("http://x.co", "www.example.com", "see www.a.com"):
        verdict = world.svc.validate_name(raw)
        assert verdict.ok is False
        assert verdict.category == "url"
        assert verdict.message.startswith("Names can't be links.")

    emoji = world.svc.validate_name("Nova🙂")
    assert emoji.category == "characters"
    assert "emoji" in emoji.message.casefold() or "letters" in emoji.message.casefold()

    assert world.svc.validate_name("Anne-Marie").name == "Anne-Marie"
    assert world.svc.validate_name("O'Neil").name == "O'Neil"
    assert world.svc.validate_name("  \"Nova\"  ").name == "Nova"


def test_unicode_normalization_and_case_insensitive_duplicate(world):
    combined = "Noe\u0308l"
    assert normalize_display_name(combined, world.svc.rules) == "Noël"
    applied = _apply(world, combined, 1)
    assert applied.status == "applied"
    assert applied.display_name == "Noël"
    assert applied.display_name == unicodedata.normalize("NFC", combined)

    again = _apply(world, "noël", 2)
    assert again.status == "unchanged"
    assert again.reason == "same_name"
    assert again.display_name == "Noël"


def test_spec6_11_non_latin_and_rtl_names_round_trip(world):
    samples = (
        ("نور", 1),
        ("किरण", 2),
        ("அருள்", 3),
        ("ನವ", 4),
        ("مريم", 5),
    )
    original = world.created.assistant_id
    for name, minutes in samples:
        result = _apply(world, name, minutes)
        assert result.status == "applied", name
        assert result.display_name == unicodedata.normalize("NFC", name)
        assert result.wake_phrase == f"Hey {result.display_name}"
        assert result.assistant_id == original
        world.db.commit()
        world.db.expire_all()
        stored = world.svc.get_profile(world.db, user_id=world.seed.user_id)
        assert stored.display_name == unicodedata.normalize("NFC", name)
        assert stored.assistant_id == original

    arabic = world.svc.get_profile(world.db, user_id=world.seed.user_id)
    # The last write is مريم. Re-read نور's letters from the catalog overlay.
    overlay = load_catalog().locale_overlays["ar"][0]
    assert overlay == "نور"
    assert any(unicodedata.bidirectional(ch) in {"R", "AL"} for ch in overlay)
    assert any(unicodedata.bidirectional(ch) in {"R", "AL"} for ch in "مريم")
    assert arabic.display_name == "مريم"
    from app.services.identity_service import profile_view
    from app.services.name_text import text_direction

    assert text_direction("مريم") == "rtl"
    assert text_direction("نور") == "rtl"
    assert text_direction("किरण") == "ltr"
    assert text_direction("Nova") == "ltr"
    assert profile_view(arabic)["text_direction"] == "rtl"
    assert profile_view(arabic)["display_name"] == "مريم"
